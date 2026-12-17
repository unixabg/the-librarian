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
    """Collects paragraph-level text from an article, skipping tables, references and navigation."""
    SKIP = {"script", "style", "table", "sup", "nav", "footer", "figure", "math"}
    BLOCK = {"p", "li", "h2", "h3", "h4", "blockquote", "dd"}

    def __init__(self):
        super().__init__()
        self.skip, self.cur, self.blocks, self.heading = 0, [], [], ""

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class", "") or ""
        if tag in self.SKIP or "reference" in cls or "navbox" in cls or "mw-ref" in cls:
            self.skip += 1
        elif tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            text = self._flush()
            if tag in ("h2", "h3", "h4") and text:
                self.heading = text

    def handle_data(self, data):
        if not self.skip:
            self.cur.append(data)

    def _flush(self):
        text = " ".join("".join(self.cur).split())
        self.cur = []
        if len(text) > 60 and not self.skip:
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
