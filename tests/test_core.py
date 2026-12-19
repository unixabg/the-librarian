"""Unit tests that need no model, no kiwix-serve and no internet.  Run:  python3 -m unittest -v"""
import json
import tempfile
import unittest
from pathlib import Path

from librarian import config, provenance, verify
from librarian.schemes import bible as refs
from librarian.core import Librarian
from librarian.text import Passage, coverage, keywords

SHELF_DOC = """---
title: Romans (King James Version)
source: Project Gutenberg ebook #10
license: Public domain (US)
review_status: reviewed
reviewed_by: Tester
reviewed_on: 2026-12-15
freshness: evergreen
---

# Romans

[Rom.8.28] And we know that all things work together for good to them that love God, to them who are the called according to his purpose.

[Rom.8.29] For whom he did foreknow, he also did predestinate to be conformed to the image of his Son.
"""


class FakeEngine:
    def __init__(self, reply, name="fake"):
        self.reply, self.name, self.calls = reply, name, 0

    def answer(self, question, passages):
        self.calls += 1
        return self.reply

    def usable(self):
        return True


def make_librarian(tmp, **overrides):
    shelf = Path(tmp, "shelf"); shelf.mkdir()
    (shelf / "rom.md").write_text(SHELF_DOC)
    cfg = config.load("/nonexistent.json")
    cfg.update({"shelf_dir": str(shelf), "var_dir": str(Path(tmp, "var")),
                "kiwix_url": "http://127.0.0.1:9", "online_mode": "never", **overrides})
    return Librarian(cfg)


class ExampleConfig(unittest.TestCase):
    def test_example_lists_every_setting(self):
        example = json.loads((Path(__file__).parent.parent / "librarian.example.json").read_text())
        self.assertEqual(list(example), list(config.DEFAULTS))
        self.assertEqual(example, config.DEFAULTS)


class Refs(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(refs.parse_refs("Quote Romans 8:28 please"), [("Rom", 8, 28, 28)])
        self.assertEqual(refs.parse_refs("1 Cor 13:4-7"), [("1Cor", 13, 4, 7)])
        self.assertEqual(refs.parse_refs("First John 4:8"), [("1John", 4, 8, 8)])
        self.assertEqual(refs.parse_refs("Psalm 23"), [("Ps", 23, None, None)])
        self.assertEqual(refs.parse_refs("I read the acts of 3 people"), [])

    def test_expand(self):
        self.assertEqual(refs.osis_list(("1Cor", 13, 4, 6)), ["1Cor.13.4", "1Cor.13.5", "1Cor.13.6"])
        self.assertEqual(refs.human("Rom.8.28"), "Romans 8:28")


GENERIC_DOC = """---
title: Water Guide
source: District health office
license: Used with permission
review_status: unreviewed
freshness: slow
---

[Water Guide §2.1] Boil water at a rolling boil for at least one minute before drinking.
"""


class Generic(unittest.TestCase):
    def test_any_collection_reference_is_found_without_a_scheme(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp)
            Path(lib.cfg["shelf_dir"], "water.md").write_text(GENERIC_DOC)
            lib.local = FakeEngine("SHOULD NOT BE CALLED")
            r = lib.ask("Quote Water Guide §2.1")
            self.assertIn("rolling boil", r["answer"])
            self.assertEqual(lib.local.calls, 0)
            self.assertIn("Not yet reviewed", r["trail"])

    def test_bible_scheme_is_optional(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp)          # no schemes enabled
            lib.local = FakeEngine("NOT_IN_SOURCES")
            self.assertNotEqual(lib.ask("Quote Romans 8:28")["engine"], "shelf (exact text)")


class Verify(unittest.TestCase):
    P = [Passage("our heart is restless, until it repose in Thee.", "Confessions")]

    def test_good(self):
        self.assertEqual(verify.check('He wrote "our heart is restless, until it repose in Thee" [1].', self.P), [])

    def test_invented_quote(self):
        probs = verify.check('He wrote "we are led by the Spirit of God and not under the law" [1].', self.P)
        self.assertTrue(any("quotation not found" in p for p in probs))

    def test_bad_citation(self):
        self.assertTrue(any("not given" in p for p in verify.check("True [4].", self.P)))
        self.assertTrue(any("does not cite" in p for p in verify.check("True.", self.P)))


class Provenance(unittest.TestCase):
    def test_roundtrip_and_expiry(self):
        meta, body = provenance.parse(SHELF_DOC)
        self.assertEqual(meta.review_status, "reviewed")
        self.assertIn("[Rom.8.28]", body)
        meta.review_by = "2000-01-01"
        self.assertEqual(meta.effective_status(), "expired")
        again, _ = provenance.parse(provenance.render(meta, body))
        self.assertEqual(again.reviewed_by, "Tester")


class Text(unittest.TestCase):
    def test_keywords_and_coverage(self):
        k = keywords("In which book of Augustine's Confessions is the heart restless?")
        self.assertIn("augustine", k)
        self.assertNotIn("book", k)
        self.assertGreater(coverage(k, "Augustine's heart is restless (Confessions)"), 0.9)


class Core(unittest.TestCase):
    def test_exact_quote_comes_from_shelf_not_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp, reference_schemes=["bible"])
            lib.local = FakeEngine("SHOULD NOT BE CALLED")
            r = lib.ask("Quote Romans 8:28 exactly")
            self.assertEqual(r["status"], "answered")
            self.assertIn("all things work together for good", r["answer"])
            self.assertEqual(lib.local.calls, 0)
            self.assertIn("Reviewed by Tester", r["trail"])

    def test_invented_quote_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp)
            lib.local = FakeEngine('Paul wrote "we are led by the Spirit of God, and we are not under the law" [1].')
            r = lib.ask("What does Paul say about things working together for good for those who love God?")
            # The invented quotation must never be shown as a clean, unflagged answer.
            self.assertTrue(r["status"] != "answered" or r["warnings"])
            self.assertEqual(lib.local.calls, 2)  # one retry with the problem spelled out

    def test_offline_unknown_is_queued(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp)
            lib.local = FakeEngine("NOT_IN_SOURCES")
            r = lib.ask("How do I repair a carburetor?")
            self.assertEqual(r["status"], "not-on-shelves")
            self.assertEqual(len(lib.files.queued()), 1)

    def test_claude_fallback_online_and_filed_for_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp, online_mode="always", claude_enabled=True, anthropic_api_key="x")
            lib.retrieve_online = lambda q: []
            lib.local = FakeEngine("NOT_IN_SOURCES", "local model")
            lib.claude = FakeEngine("All things work together for good to them that love God [1].", "Claude")
            r = lib.ask("What does Paul say about things working together for good for those who love God?")
            self.assertEqual(r["status"], "answered")
            self.assertEqual(r["engine"], "Claude")
            self.assertEqual(r["route"], "online")
            self.assertTrue(Path(r["filed_for_review"]).exists())

    def test_blocked_phrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp, blocked_phrases=["forbidden topic"])
            self.assertEqual(lib.ask("tell me about the Forbidden Topic")["status"], "refused")

    def test_child_profile_never_goes_online(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = make_librarian(tmp, online_mode="always")
            called = []
            lib.retrieve_online = lambda q: called.append(q) or []
            lib.local = FakeEngine("NOT_IN_SOURCES")
            lib.ask("How do I repair a carburetor?", "child")
            self.assertEqual(called, [])


class Voice(unittest.TestCase):
    def test_speech_drops_citations_and_names_source(self):
        from librarian.voice import to_speech
        res = {"status": "answered", "route": "local", "answer": "It was fought in 1066 [1] [2].",
               "sources": [{"title": "Battle of Hastings", "ref": ""}]}
        self.assertEqual(to_speech(res),
                         "It was fought in 1066. Source: Battle of Hastings, from the library's shelves.")

    def test_long_answers_are_cut_at_a_sentence(self):
        from librarian.voice import to_speech
        res = {"status": "not-on-shelves", "answer": "One sentence here. " * 80, "sources": []}
        out = to_speech(res, max_chars=100)
        self.assertLessEqual(len(out), 100)
        self.assertTrue(out.endswith("."))


if __name__ == "__main__":
    unittest.main()
