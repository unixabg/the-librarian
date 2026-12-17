"""Command line:

    python3 -m librarian serve            start the web page and API
    python3 -m librarian ask "question"   ask once and print the answer
    python3 -m librarian index            re-index the shelf folder
    python3 -m librarian status           show what is connected
    python3 -m librarian queue            list questions waiting for a connection
    python3 -m librarian run-queue        answer queued questions now (needs a connection)
"""
import argparse
import json
import sys

from . import config, web
from .core import Librarian


def main(argv=None):
    ap = argparse.ArgumentParser(prog="librarian")
    ap.add_argument("--config", help="path to librarian.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve"); s.add_argument("--host"); s.add_argument("--port", type=int)
    a = sub.add_parser("ask"); a.add_argument("question"); a.add_argument("--profile"); a.add_argument("--json", action="store_true")
    sub.add_parser("index"); sub.add_parser("status"); sub.add_parser("queue"); sub.add_parser("run-queue")
    args = ap.parse_args(argv)

    cfg = config.load(args.config)
    lib = Librarian(cfg)

    if args.cmd == "serve":
        from .server import serve
        serve(lib, args.host or cfg["host"], args.port or cfg["port"])
    elif args.cmd == "ask":
        r = lib.ask(args.question, args.profile)
        if args.json:
            print(json.dumps(r, indent=2))
        else:
            print(r["answer"], "\n")
            for s in r["sources"]:
                print(f"  [{s['n']}] {s['title']} {s['ref']}  ({s['badge']})")
            print("\n  " + r["trail"] + f"  ({r['seconds']}s)")
            for w in r["warnings"]:
                print("  check:", w)
    elif args.cmd == "index":
        print(f"{lib.shelf.refresh()} shelf files indexed; documents, passages = {lib.shelf.count()}")
    elif args.cmd == "status":
        print(json.dumps({"local_model": lib.local.available(), "kiwix": lib.kiwix.available(),
                          "kiwix_books": lib.kiwix.books(), "shelf (docs, passages)": lib.shelf.count(),
                          "online": web.online(cfg), "claude": lib.claude.usable(),
                          "queued": len(lib.files.queued())}, indent=2))
    elif args.cmd == "queue":
        for item in lib.files.queued():
            print(f"{item['queued']}  {item['question']}  ({item['reason']})")
    elif args.cmd == "run-queue":
        if not web.online(cfg):
            print("No connection; nothing done.")
            return 1
        for item in lib.files.queued():
            r = lib.ask(item["question"])
            print(f"- {item['question']}: {r['status']}")
            if r["status"] == "answered":
                lib.files.done(item["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
