"""The Librarian core: decides what to look up, which engine answers, whether to trust the
answer, and how to label it. It stores no books and runs no model itself."""
import re
import threading
import time

from . import provenance, schemes, verify, web
from .files import Files
from .kiwix import Kiwix
from .models import NOT_FOUND, Claude, Local
from .shelf import Shelf
from .text import Passage, coverage, focus, keywords, proper_words

QUOTE_INTENT = re.compile(r"\b(quote|text of|what does .* say|read me|recite|word for word|exact words)\b", re.I)
QUOTED = re.compile(r"[\"'\u2018\u201c]([^\"'\u2019\u201d]{8,})[\"'\u2019\u201d]")
PHRASE = re.compile(r"(?:[A-Z][\w'’-]+(?:\s+(?:of|the|de|and|in)\s+|\s+)?){1,5}")


class Librarian:
    def __init__(self, cfg):
        self.cfg = cfg
        self.shelf = Shelf(cfg["shelf_dir"], cfg["var_dir"])
        self.kiwix = Kiwix(cfg["kiwix_url"], cfg["kiwix_books"])
        self.local = Local(cfg)
        self.claude = Claude(cfg)
        self.files = Files(cfg["var_dir"])
        self.schemes = schemes.load(cfg.get("reference_schemes", []))
        self.model_lock = threading.Lock()   # small machines answer one question at a time
        self.shelf.refresh()

    # ------------------------------------------------------------------ retrieval
    @staticmethod
    def _exact_bonus(question, p):
        """Passages containing a phrase the user put in quotation marks go to the top, and
        passages from an article whose title the question names (e.g. 'Battle of Hastings') rise."""
        from .text import normalize
        hay = normalize(p.title + " " + p.text)
        bonus = sum(1.0 for q in QUOTED.findall(question) if normalize(q) in hay)
        title = normalize(p.title)
        if len(title) > 4 and title in normalize(question):
            bonus += 0.5
        return bonus

    def _phrases(self, question, keys):
        found = [m.group(0).strip() for m in PHRASE.finditer(question)]
        skip = {"what", "which", "who", "whom", "whose", "how", "when", "where", "why", "is", "was", "were",
                "are", "do", "does", "did", "can", "could", "should", "in", "quote", "explain", "the", "tell"}
        found = [p for p in found if len(p) > 3 and p.split()[0].lower() not in skip]
        if keys:
            found.append(" ".join(keys[:6]))
        return list(dict.fromkeys(found))[:4]

    def retrieve_local(self, question, profile):
        keys = keywords(question)
        exact = self.shelf.refs_in(question)
        for scheme in self.schemes:
            exact += [p for p in self.shelf.by_ref(scheme.find(question)) if p.ref not in {e.ref for e in exact}]
        cands = list(self.shelf.search(question))
        books = profile.get("books") or self.kiwix.books()
        seen_links = set()
        for book in books:
            links = []
            for phrase in self._phrases(question, keys):
                links += self.kiwix.suggest(phrase, book, n=2)
            links += self.kiwix.search(" ".join(keys[:6]), book, n=3)
            for title, link in links:
                if link in seen_links or len(seen_links) >= 12:
                    continue
                seen_links.add(link)
                cands += self.kiwix.passages(title, link)
        self._weights = self.shelf.weights(keys)
        for name in proper_words(question) & set(keys):   # names are rare by nature, whatever the stemmer says
            self._weights[name] = max(self._weights.get(name, 1.0), 6.0)
        for p in cands:
            p.score = coverage(keys, p.title + " " + p.ref + " " + p.text, self._weights)
            p.rank = p.score + 0.5 * (focus(keys, p.text, self._weights) - coverage(keys, p.text, self._weights)) \
                + self._exact_bonus(question, p)
        cands.sort(key=lambda p: (p.rank, p.origin == "shelf"), reverse=True)
        top = cands[0].rank if cands else 0
        cands = [p for p in cands if p.rank >= 0.6 * top]   # drop weak matches that only add noise
        picked, texts, per_title = [], set(), {}
        for p in exact + cands:
            key = p.text[:120]
            if key in texts:
                continue
            if p not in exact and per_title.get(p.title, 0) >= 3:   # keep sources varied
                continue
            texts.add(key)
            per_title[p.title] = per_title.get(p.title, 0) + 1
            picked.append(p)
            if len(picked) >= max(self.cfg["max_passages"], len(exact)):
                break
        best = max([p.score for p in cands] + [1.0 if exact else 0.0])
        return exact, picked, best

    def retrieve_online(self, question):
        keys = keywords(question)
        out = web.wikipedia(self.cfg, question) + web.search(self.cfg, question)
        weights = self.shelf.weights(keys)
        for p in out:
            p.score = coverage(keys, p.title + " " + p.text, weights)
            p.rank = p.score + 0.5 * (focus(keys, p.text, weights) - coverage(keys, p.text, weights)) \
                + self._exact_bonus(question, p)
        return sorted(out, key=lambda p: p.rank, reverse=True)

    # ------------------------------------------------------------------ answering
    def _claude_allowed(self, profile):
        return bool(profile.get("claude") and self.claude.usable()
                    and self.files.claude_calls_today() < self.cfg["claude_daily_limit"])

    def _run(self, engine, question, passages):
        answer = engine.answer(question, passages)
        if answer.strip().upper().startswith(NOT_FOUND):
            return answer, ["sources do not answer the question"]
        problems = verify.check(answer, passages)
        if problems:  # one retry with the problems spelled out
            note = question + "\n(Your previous answer had problems: " + "; ".join(problems) + \
                ". Answer again, citing sources and quoting exactly.)"
            answer = engine.answer(note, passages)
            if answer.strip().upper().startswith(NOT_FOUND):
                return answer, ["sources do not answer the question"]
            problems = verify.check(answer, passages)
        return answer, problems

    def ask(self, question, profile_name=None):
        t0 = time.time()
        question = " ".join(question.split())[:1000]
        pname = profile_name if profile_name in self.cfg["profiles"] else self.cfg["default_profile"]
        profile = self.cfg["profiles"][pname]
        res = {"question": question, "profile": pname, "answer": "", "status": "", "route": "local",
               "engine": "", "sources": [], "trail": "", "warnings": []}

        low = question.lower()
        if any(b.lower() in low for b in self.cfg["blocked_phrases"]):
            self.files.bump("refused")
            return self._finish(res, t0, status="refused",
                                answer="That's not something this library can help with.")

        self.shelf.refresh()
        exact, passages, best = self.retrieve_local(question, profile)

        # 1. Exact references with a quote request: answer straight from the shelf, no model.
        if exact and (QUOTE_INTENT.search(question) or len(keywords(question)) <= 3):
            cites = " ".join(f"[{i}]" for i in range(1, len(exact) + 1))
            text = " ".join(p.text for p in exact)
            first = schemes.human(self.schemes, exact[0].ref)
            last = schemes.human(self.schemes, exact[-1].ref)
            span = first if len(exact) == 1 else f"{first} to {last}"
            res["answer"] = f"{span} ({exact[0].title}): “{text}” {cites}"
            self.files.bump("answered:shelf-exact")
            return self._finish(res, t0, status="answered", route="local", engine="shelf (exact text)",
                                used=list(enumerate(exact, 1)))

        # 2. Online-first when allowed: add fresh sources; prefer Claude if it is enabled.
        is_online = profile.get("web", False) and web.online(self.cfg)
        engine = self.local
        if is_online:
            online_p = self.retrieve_online(question)
            # Reviewed shelf passages get a small preference over unreviewed web text.
            pool = sorted(passages + online_p,
                          key=lambda p: p.rank + (0.1 if p.origin == "shelf" else 0), reverse=True)
            top = pool[0].rank if pool else 0
            passages = [p for p in pool if p.rank >= 0.6 * top][: self.cfg["max_passages"]]
            if self._claude_allowed(profile) and self.cfg.get("claude_first", False):
                engine = self.claude
        elif best < 0.34:
            self.files.queue_question(question, "nothing relevant on the shelves")
            self.files.bump("queued")
            return self._finish(res, t0, status="not-on-shelves",
                                answer="I couldn't find this on the library's shelves. I've saved the "
                                       "question so it can be looked up the next time we're online.")

        if not passages:
            return self._finish(res, t0, status="no-sources", answer="I found no sources for this question.")

        with self.model_lock:
            try:
                answer, problems = self._run(engine, question, passages)
                if engine is self.claude:
                    self.files.bump(f"claude:{time.strftime('%Y-%m-%d')}")
            except Exception as e:  # engine unreachable: fall back to the local model once
                if engine is self.claude:
                    res["warnings"].append(f"Claude unavailable ({e.__class__.__name__}); used local model.")
                    engine = self.local
                    answer, problems = self._run(engine, question, passages)
                else:
                    return self._finish(res, t0, status="error", answer=f"The local model is not reachable: {e}")

        failed = NOT_FOUND in answer.upper() and len(answer) < 400 or "does not cite any source" in problems
        if failed and engine is self.local and is_online and self._claude_allowed(profile):
            # The small model could not answer from the sources; let Claude try with the same sources.
            with self.model_lock:
                try:
                    answer, problems = self._run(self.claude, question, passages)
                    engine = self.claude
                    self.files.bump(f"claude:{time.strftime('%Y-%m-%d')}")
                    failed = NOT_FOUND in answer.upper() and len(answer) < 400 or "does not cite any source" in problems
                except Exception as e:
                    res["warnings"].append(f"Claude unavailable ({e.__class__.__name__}).")
        if failed:
            if not is_online:
                self.files.queue_question(question, "shelves did not answer it")
            self.files.bump("not-found")
            return self._finish(res, t0, status="not-on-shelves", engine=engine.name, used=[],
                                answer="The sources I found don't answer this reliably. " +
                                       ("I've saved the question for the next time we're online."
                                        if not is_online else "Try rephrasing, or ask a librarian."),
                                closest=passages[:3])
        res["warnings"] += problems
        used = verify.used_sources(answer, passages)
        route = "online" if (engine is self.claude or any(p.origin == "web" for _, p in used)) else "local"
        res["answer"] = answer
        if route == "online":
            path = self.files.file_for_review(question, answer, used, route, engine.name)
            res["filed_for_review"] = str(path)
        self.files.bump(f"answered:{route}")
        return self._finish(res, t0, status="answered", route=route, engine=engine.name, used=used)

    # ------------------------------------------------------------------ labelling
    def _finish(self, res, t0, status, answer=None, route=None, engine=None, used=(), closest=()):
        if answer is not None:
            res["answer"] = answer
        res["status"] = status
        if route:
            res["route"] = route
        if engine:
            res["engine"] = engine
        res["sources"] = [self._source(n, p) for n, p in used]
        if closest:
            res["closest"] = [self._source(i, p) for i, p in enumerate(closest, 1)]
        res["trail"] = self._trail(res)
        res["seconds"] = round(time.time() - t0, 1)
        return res

    def _source(self, n, p: Passage):
        m = p.meta or {}
        status = m.get("review_status", "unreviewed")
        if p.origin == "shelf":
            pm = provenance.Meta(**{k: v for k, v in m.items() if k in provenance.Meta.__dataclass_fields__})
            status = pm.effective_status()
            badge = provenance.BADGE.get(status, status)
            if m.get("reviewed_by") and status in ("reviewed", "peer-confirmed"):
                badge += f" by {m['reviewed_by']}" + (f", {m['reviewed_on']}" if m.get("reviewed_on") else "")
        else:
            badge = "External source, not reviewed here"
        return {"n": n, "title": p.title, "ref": schemes.human(self.schemes, p.ref) if p.ref else "", "origin": p.origin,
                "url": p.url, "source": m.get("source", ""), "license": m.get("license", ""),
                "status": status, "badge": badge, "excerpt": p.text[:300]}

    @staticmethod
    def _trail(res):
        if res["status"] not in ("answered",):
            return {"refused": "Refused by library policy",
                    "not-on-shelves": "Not answered · saved for review" }.get(res["status"], res["status"])
        where = "From the local library" if res["route"] == "local" else "Checked online"
        parts = [where, f"answered by {res['engine']}", time.strftime("%Y-%m-%d")]
        if res["sources"]:
            parts.append("Sources: " + "; ".join(
                f"{s['title']}{' ' + s['ref'] if s['ref'] and s['ref'] not in s['title'] else ''} ({s['badge']})"
                for s in res["sources"]))
        if res["route"] == "online":
            parts.append("Not yet reviewed by a person")
        return " · ".join(parts)
