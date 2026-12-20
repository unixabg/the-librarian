"""Small text helpers shared by retrieval and verification."""
import re
import unicodedata
from dataclasses import dataclass, field

STOPWORDS = set("""
a about above after again against all am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have
having he her here hers herself him himself his how i if in into is it its itself just me more most
my myself no nor not now of off on once only or other our ours ourselves out over own same she should
so some such than that the their theirs them themselves then there these they this those through to
too under until up very was we were what when where which while who whom why will with would you your
yours yourself yourselves tell explain describe say says said give please brief briefly short
sentence sentences answer quote exactly version show steps one two three word words kind sort
book chapter verse passage page line paragraph where which find
""".split())

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")


def normalize(s):
    s = unicodedata.normalize("NFKD", s)
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def words(s):
    return [w[:-2] if w.endswith("'s") else w for w in _WORD.findall(normalize(s))]


def stem(w):
    for suf in ("ings", "ing", "ies", "es", "s", "ed"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def proper_words(question):
    """Capitalised words that are not just the first word of a sentence: likely names."""
    return {re.sub(r"'s$", "", w.lower()) for w in re.findall(r"(?<![.?!]\s)(?<!^)\b[A-Z][a-z]+", question)}


def search_words(question):
    """Content words in their original form, for search engines that do their own stemming
    (Kiwix): 'process listening port', not 'proces listen port'."""
    seen, out = set(), []
    for w in words(question):
        w = w.rstrip("'")
        if w not in STOPWORDS and (len(w) >= 3 or w.isdigit()) and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def keywords(question):
    """Content words of a question, de-duplicated, in order. Ordinary words are stemmed;
    capitalised words (names like 'Hastings') are kept whole so 'Hastings' never becomes 'hast'."""
    proper = proper_words(question)
    seen, out = set(), []
    for w in words(question):
        w = w[:-2] if w.endswith("'s") else w.rstrip("'")
        if w in STOPWORDS or len(w) < 3 and not w.isdigit():
            continue
        s = w if w in proper else stem(w)
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def coverage(keys, text, weights=None):
    """Weighted share of the question's keywords that appear in the text (0..1).
    Rare words (high weight) count for more than common ones like 'god' or 'book'."""
    if not keys:
        return 0.0
    weights = weights or {}
    ws = words(text)
    present = set(ws) | {stem(w) for w in ws}
    total = sum(weights.get(k, 1.0) for k in keys)
    return sum(weights.get(k, 1.0) for k in keys if k in present) / total


_SENT = re.compile(r"[.;:?!]\s+")


def focus(keys, text, weights=None):
    """Coverage plus a bonus when the keywords sit together in one sentence."""
    base = coverage(keys, text, weights)
    best = max((coverage(keys, s, weights) for s in _SENT.split(text) if s), default=0.0)
    return base + 0.5 * best


@dataclass
class Passage:
    text: str
    title: str
    ref: str = ""
    origin: str = "shelf"          # shelf | kiwix | web
    url: str = ""
    score: float = 0.0
    meta: dict = field(default_factory=dict)   # provenance fields

    def label(self):
        bits = [self.title]
        if self.ref and self.ref not in self.title:
            bits.append(self.ref)
        return " — ".join(b for b in bits if b)
