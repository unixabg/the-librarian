#!/usr/bin/env python3
"""Add any plain-text or Markdown document to the shelf, with a provenance header.

Works for anything you have the right to keep: manuals, health guides, school notes, policies,
local history, transcripts. Paragraphs become passages; with --refs each passage gets a
reference like [Water Guide §3.2] (section 3, paragraph 2) that people can ask for directly.

    python3 tools/import_text.py water-guide.txt shelf/health/water-guide.md \
        --title "Safe Drinking Water Guide" --source "District health office, 2025" \
        --license "Used with permission" --freshness slow --review-by 2027-12-31 --refs "Water Guide"

Section breaks are Markdown headings (# ...) or lines in ALL CAPS.
"""
import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from librarian import provenance  # noqa: E402

HEADING = re.compile(r"^(#{1,6}\s+.+|[A-Z0-9][A-Z0-9 ,.'():-]{3,80})$")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("source_file")
    ap.add_argument("out_file")
    ap.add_argument("--title", required=True)
    ap.add_argument("--source", required=True, help="where it came from")
    ap.add_argument("--license", required=True, help="your right to keep it, e.g. 'Public domain', 'CC BY 4.0'")
    ap.add_argument("--source-url", default="")
    ap.add_argument("--freshness", default="slow", choices=["evergreen", "slow", "fast", "live"])
    ap.add_argument("--review-by", default="", help="date after which it counts as expired")
    ap.add_argument("--reviewed-by", default="")
    ap.add_argument("--author", default="human", choices=["human", "ai-assisted", "ai-generated"])
    ap.add_argument("--refs", default="", help="prefix for per-paragraph references, e.g. 'Water Guide'")
    args = ap.parse_args()

    raw = Path(args.source_file).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    if "*** START OF" in raw and "*** END OF" in raw:   # Project Gutenberg boilerplate
        raw = raw[raw.index("*** START OF"):raw.index("*** END OF")]
        raw = raw[raw.index("\n") + 1:]
    out, section, para = [], 0, 0
    for block in re.split(r"\n\s*\n", raw):
        lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
        if not lines:
            continue
        if len(lines) == 1 and HEADING.match(lines[0]) and len(lines[0].split()) <= 12:
            section, para = section + 1, 0
            out.append("# " + lines[0].lstrip("#").strip())
            continue
        para += 1
        text = " ".join(lines)
        if args.refs:
            ref = f"{args.refs} §{section}.{para}" if section else f"{args.refs} ¶{para}"
            out.append(f"[{ref}] {text}")
        else:
            out.append(text)
    meta = provenance.Meta(
        title=args.title, source=args.source, source_url=args.source_url, license=args.license,
        review_status="reviewed" if args.reviewed_by else "unreviewed", reviewed_by=args.reviewed_by,
        reviewed_on=dt.date.today().isoformat() if args.reviewed_by else "",
        freshness=args.freshness, review_by=args.review_by, author=args.author)
    Path(args.out_file).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_file).write_text(provenance.render(meta, "\n\n".join(out)), encoding="utf-8")
    print(f"Wrote {sum(1 for l in out if not l.startswith('# '))} passages to {args.out_file}")


if __name__ == "__main__":
    main()
