"""Reference scheme for the Bible: turns "Romans 8:28" or "1 Cor 13:4-7" into OSIS ids like
"Rom.8.28", matching how tools/import_kjv.py stores verses. An example of a reference scheme;
other collections (laws, standards, manuals, encyclopedias) can add their own the same way.
"""
import re

# (OSIS code, canonical name) in KJV order.
BOOKS = [
    ("Gen", "Genesis"), ("Exod", "Exodus"), ("Lev", "Leviticus"), ("Num", "Numbers"),
    ("Deut", "Deuteronomy"), ("Josh", "Joshua"), ("Judg", "Judges"), ("Ruth", "Ruth"),
    ("1Sam", "1 Samuel"), ("2Sam", "2 Samuel"), ("1Kgs", "1 Kings"), ("2Kgs", "2 Kings"),
    ("1Chr", "1 Chronicles"), ("2Chr", "2 Chronicles"), ("Ezra", "Ezra"), ("Neh", "Nehemiah"),
    ("Esth", "Esther"), ("Job", "Job"), ("Ps", "Psalms"), ("Prov", "Proverbs"),
    ("Eccl", "Ecclesiastes"), ("Song", "Song of Solomon"), ("Isa", "Isaiah"), ("Jer", "Jeremiah"),
    ("Lam", "Lamentations"), ("Ezek", "Ezekiel"), ("Dan", "Daniel"), ("Hos", "Hosea"),
    ("Joel", "Joel"), ("Amos", "Amos"), ("Obad", "Obadiah"), ("Jonah", "Jonah"),
    ("Mic", "Micah"), ("Nah", "Nahum"), ("Hab", "Habakkuk"), ("Zeph", "Zephaniah"),
    ("Hag", "Haggai"), ("Zech", "Zechariah"), ("Mal", "Malachi"),
    ("Matt", "Matthew"), ("Mark", "Mark"), ("Luke", "Luke"), ("John", "John"), ("Acts", "Acts"),
    ("Rom", "Romans"), ("1Cor", "1 Corinthians"), ("2Cor", "2 Corinthians"), ("Gal", "Galatians"),
    ("Eph", "Ephesians"), ("Phil", "Philippians"), ("Col", "Colossians"),
    ("1Thess", "1 Thessalonians"), ("2Thess", "2 Thessalonians"), ("1Tim", "1 Timothy"),
    ("2Tim", "2 Timothy"), ("Titus", "Titus"), ("Phlm", "Philemon"), ("Heb", "Hebrews"),
    ("Jas", "James"), ("1Pet", "1 Peter"), ("2Pet", "2 Peter"), ("1John", "1 John"),
    ("2John", "2 John"), ("3John", "3 John"), ("Jude", "Jude"), ("Rev", "Revelation"),
]
NAME = dict(BOOKS)

_EXTRA = {
    "Ps": ["psalm", "psa", "pss"], "Song": ["song of songs", "canticles", "sos"],
    "Rev": ["revelations", "apocalypse"], "Matt": ["mt"], "Mark": ["mk", "mrk"],
    "Luke": ["lk"], "John": ["jn", "jhn"], "Exod": ["ex"], "Deut": ["dt"],
    "Judg": ["jdg"], "Phil": ["php"], "Phlm": ["phm"], "Jas": ["jm"], "Prov": ["pr", "prv"],
    "Eccl": ["qoheleth", "ecc"], "Ezek": ["ezk"], "Obad": ["ob"], "Zeph": ["zep"],
}
_ORDINALS = {"1": ["1", "i", "first", "1st"], "2": ["2", "ii", "second", "2nd"],
             "3": ["3", "iii", "third", "3rd"]}


def _aliases():
    out = {}
    for code, name in BOOKS:
        forms = {name.lower(), code.lower()}
        m = re.match(r"([123]) ?(.+)", name)
        if m:
            num, rest = m.groups()
            rest_code = code[1:].lower()
            for o in _ORDINALS[num]:
                for r in (rest.lower(), rest_code, rest.lower()[:3]):
                    forms.add(f"{o} {r}")
                    if o.isdigit():
                        forms.add(f"{o}{r}")
        else:
            forms.add(name.lower()[:3])
        forms.update(_EXTRA.get(code, []))
        for f in forms:
            out.setdefault(f, code)
    return out


ALIASES = _aliases()
_alias_pattern = "|".join(sorted((re.escape(a) for a in ALIASES), key=len, reverse=True))
REF_RE = re.compile(
    rf"\b({_alias_pattern})\.?\s+(\d{{1,3}})(?::(\d{{1,3}})(?:\s*[-–]\s*(\d{{1,3}}))?)?\b",
    re.IGNORECASE,
)


def parse_refs(text):
    """Return a list of (osis_book, chapter, first_verse or None, last_verse or None)."""
    found = []
    for m in REF_RE.finditer(text):
        alias, ch, v1, v2 = m.groups()
        code = ALIASES.get(alias.lower())
        if not code:
            continue
        # Short aliases like "job" or "acts" are ordinary words; require a chapter:verse for them.
        if len(alias) <= 4 and not v1 and alias.lower() not in ("ps", "psalm"):
            continue
        found.append((code, int(ch), int(v1) if v1 else None, int(v2) if v2 else (int(v1) if v1 else None)))
    return found


def osis_list(ref, max_verses=40):
    """Expand a parsed ref into individual OSIS verse ids (or a chapter prefix if no verse)."""
    code, ch, v1, v2 = ref
    if v1 is None:
        return [f"{code}.{ch}."]
    return [f"{code}.{ch}.{v}" for v in range(v1, min(v2, v1 + max_verses - 1) + 1)]


def human(osis):
    """'Rom.8.28' -> 'Romans 8:28'; None for ids that are not Bible verses."""
    parts = osis.split(".")
    if len(parts) == 3 and parts[0] in NAME:
        return f"{NAME[parts[0]]} {parts[1]}:{parts[2]}"
    return None


def find(question):
    """Stored ids for every Bible reference in the question."""
    out = []
    for r in parse_refs(question):
        out += osis_list(r)
    return out
