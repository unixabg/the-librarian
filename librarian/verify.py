"""Checks every answer before it is shown.

1. Every [n] citation must point to a source that was actually given.
2. Any quotation of five or more words must appear word-for-word in one of the sources.
3. A substantive answer must cite at least one source.
4. Each sentence with a citation should share its main words with the sources it cites. This catches
   a model answering from memory and attaching an unrelated source. The model retries once; if the
   problem remains, the answer is shown with the warning (a paraphrase can also trip this check).

These are cheap, deterministic checks that catch the most common small-model failure:
confidently inventing a quotation or a reference.
"""
import re

from .text import coverage, keywords, normalize

CITE = re.compile(r"\[(\d{1,2})\]")
QUOTE = re.compile(r'["“]([^"”]{20,})["”]')
SENTENCE = re.compile(r"(?<=[.!?])\s+(?!\[)")   # keep "... programmer. [2]" with its sentence
UNSUPPORTED = "cited source does not support"
SUPPORT = 0.25        # share of a sentence's content words that must appear in the sources it cites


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
    for sentence in SENTENCE.split(answer):
        nums = sorted({int(n) for n in CITE.findall(sentence) if 1 <= int(n) <= len(passages)})
        keys = keywords(CITE.sub(" ", sentence))
        if not nums or len(keys) < 3:
            continue
        text = " ".join(passages[n - 1].title + " " + passages[n - 1].text for n in nums)
        if coverage(keys, text) < SUPPORT:
            claim = " ".join(CITE.sub("", sentence).split())
            problems.append(f'{UNSUPPORTED} {nums}: "{claim[:70]}"')
    return problems


def used_sources(answer, passages):
    nums = sorted({int(n) for n in CITE.findall(answer) if 1 <= int(n) <= len(passages)})
    return [(n, passages[n - 1]) for n in nums]
