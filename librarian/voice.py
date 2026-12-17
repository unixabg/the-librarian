"""Turns a Librarian answer into something pleasant to hear aloud, for voice front ends such as
akin-assistant. Citation numbers are removed and the trail is spoken as one short sentence."""
import re

MAX_CHARS = 700   # akin-assistant keeps the first 800 characters of a custom reply


def to_speech(res, max_chars=MAX_CHARS):
    text = re.sub(r"\s*\[\d{1,2}\](?:\s*\[\d{1,2}\])*", "", res.get("answer", ""))
    text = re.sub(r"\s+", " ", text).replace(" .", ".").strip()
    sources = res.get("sources") or []
    if res.get("status") == "answered" and sources:
        names = []
        for s in sources:
            name = s["title"]
            if s.get("ref") and s["ref"] not in name and len(sources) == 1:
                name += ", " + s["ref"]
            if name not in names:
                names.append(name)
        where = "from the library's shelves" if res.get("route") == "local" else "found online, not yet reviewed"
        tail = f" Source: {' and '.join(names[:2])}, {where}."
    else:
        tail = ""
    room = max_chars - len(tail)
    if len(text) > room:
        cut = text[:room].rsplit(". ", 1)[0]
        text = (cut if len(cut) > room // 2 else text[:room].rsplit(" ", 1)[0]) + "."
    return text + tail
