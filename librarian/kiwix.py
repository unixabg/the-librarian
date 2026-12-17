"""Client for kiwix-serve (from the kiwix-tools package). Talks only HTTP, so kiwix-serve can be
upgraded or moved to another machine without changing this code."""
import re
import urllib.parse
import xml.etree.ElementTree as ET
from functools import lru_cache
from html.parser import HTMLParser

from .net import get
from .text import Passage


class _Text(HTMLParser):
    """Collects paragraph-level text from an article, skipping tables, references and navigation.
    Keeps a stack of open tags so a skipped region ends exactly where its element ends."""
    SKIP_TAGS = {"script", "style", "table", "sup", "nav", "footer", "figure", "math"}
    SKIP_CLASSES = ("reference", "navbox", "mw-ref", "infobox", "hatnote", "thumb", "metadata", "mw-references")
    BLOCK = {"p", "li", "h2", "h3", "h4", "blockquote", "dd"}
    VOID = {"br", "img", "meta", "link", "input", "hr", "wbr", "area", "base", "col", "source", "track", "embed"}

    def __init__(self):
        super().__init__()
        self.stack, self.cur, self.blocks, self.heading = [], [], [], ""

    def _skipping(self):
        return any(skip for _, skip in self.stack)

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        classes = (dict(attrs).get("class", "") or "").split()
        skip = tag in self.SKIP_TAGS or (tag not in ("html", "body") and any(
            c.startswith(prefix) for c in classes for prefix in self.SKIP_CLASSES))
        if tag in self.BLOCK and not self._skipping():
            self._flush()
        self.stack.append((tag, skip))

    def handle_endtag(self, tag):
        if not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break
        if tag in self.BLOCK and not self._skipping():
            text = self._flush()
            if tag in ("h2", "h3", "h4") and text:
                self.heading = text

    def handle_data(self, data):
        if not self._skipping():
            self.cur.append(data)

    def _flush(self):
        text = " ".join("".join(self.cur).split())
        self.cur = []
        if len(text) > 60:
            self.blocks.append((self.heading, text))
        return text


class Kiwix:
    def __init__(self, base_url, books=None):
        self.base = base_url.rstrip("/")
        self._books = books or []

    def available(self):
        try:
            get(self.base + "/catalog/v2/entries", timeout=3)
            return True
        except Exception:
            return False

    def books(self):
        if self._books:
            return self._books
        try:
            xml = get(self.base + "/catalog/v2/entries?count=200", timeout=5)
        except Exception:
            return []
        self._books = sorted(set(re.findall(r'href="/content/([^"/]+)"', xml)))
        return self._books

    def search(self, query, book, n=5):
        q = urllib.parse.urlencode({"books.name": book, "pattern": query, "format": "xml", "pageLength": n})
        try:
            root = ET.fromstring(get(f"{self.base}/search?{q}", timeout=10))
        except Exception:
            return []
        hits = []
        for item in root.iter("item"):
            title, link = item.findtext("title"), item.findtext("link")
            if title and link:
                hits.append((title, link))
        return hits

    def suggest(self, term, book, n=3):
        """Title matches (better than full-text for names like 'Council of Chalcedon')."""
        q = urllib.parse.urlencode({"content": book, "term": term, "count": n})
        try:
            import json
            items = json.loads(get(f"{self.base}/suggest?{q}", timeout=5))
        except Exception:
            return []
        return [(i["value"], f"/content/{book}/{i['path']}") for i in items if i.get("kind") == "path" and i.get("path")]

    @lru_cache(maxsize=256)
    def article(self, link):
        """Return [(heading, paragraph), ...] for an article link like /content/book/Title."""
        try:
            html = get(self.base + link, timeout=10)
        except Exception:
            return []
        p = _Text()
        p.feed(html)
        return p.blocks

    def passages(self, title, link, book_label=""):
        out = []
        for heading, para in self.article(link):
            out.append(Passage(para, title, ref=heading, origin="kiwix", url=self.base + link,
                               meta={"source": book_label or link.split("/")[2], "review_status": "external",
                                     "license": "CC BY-SA (Wikipedia)" if "wikipedia" in link else ""}))
        return out
