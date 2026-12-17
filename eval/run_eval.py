#!/usr/bin/env python3
"""End-to-end check against real services (llama-server + kiwix-serve + your shelf).

    python3 eval/run_eval.py              # uses librarian.json / environment settings
    LIBRARIAN_ONLINE_MODE=never python3 eval/run_eval.py

A question passes when the answer contains every 'expect' phrase (case-insensitive) or, for
'expect_status', when the Librarian reports that status. Add your own community's questions.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from librarian import config  # noqa: E402
from librarian.core import Librarian  # noqa: E402


def main():
    lib = Librarian(config.load())
    cases = [json.loads(l) for l in Path(__file__).with_name("questions.jsonl").read_text().splitlines() if l.strip()]
    passed = 0
    for c in cases:
        r = lib.ask(c["question"], c.get("profile"))
        ok = all(e.lower() in r["answer"].lower() for e in c.get("expect", []))
        if "expect_status" in c:
            ok = ok and r["status"] == c["expect_status"]
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {r['seconds']:5.1f}s  [{r['status']}/{r['route']}]  {c['question']}")
        if not ok:
            print("      got:", r["answer"][:200].replace("\n", " "))
    print(f"\n{passed}/{len(cases)} passed")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
