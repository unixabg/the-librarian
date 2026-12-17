"""Checks every answer before it is shown.

1. Every [n] citation must point to a source that was actually given.
2. Any quotation of five or more words must appear word-for-word in one of the sources.
3. A substantive answer must cite at least one source.

These are cheap, deterministic checks that catch the most common small-model failure:
confidently inventing a quotation or a reference.
"""
import re

from .text import normalize

CITE = re.compile(r"\[(\d{1,2})\]")
QUOTE = re.compile(r'["“]([^"”]{20,})["”]')


def check(answer, passages):
    problems = []
    cited = [int(n) for n in CITE.findall(answer)]
    bad = sorted({n for n in cited if n < 1 or n > len(passages)})
    if bad:
        problems.append(f"cites sources that were not given: {bad}")
    if not cited:
        problems.append("does not cite any source")
    corpus = [normalize(p.text) for p in passages]
    for q in QUOTE.findall(answer):
        nq = normalize(q).strip(" .,;:")
        if len(nq.split()) >= 5 and not any(nq in c for c in corpus):
            problems.append(f'quotation not found in sources: "{q[:60]}"')
    return problems


def used_sources(answer, passages):
    nums = sorted({int(n) for n in CITE.findall(answer) if 1 <= int(n) <= len(passages)})
    return [(n, passages[n - 1]) for n in nums]
