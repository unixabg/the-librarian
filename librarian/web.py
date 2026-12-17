"""Online sources, used only when a connection exists and the profile allows it.

- Live Wikipedia through its public API (plain-text extracts).
- General web search through ddgs (pip install ddgs) or your own SearXNG instance.
Safe search is passed through to both search back-ends.
"""
import json
import urllib.parse

from .net import get
from .text import Passage


def online(cfg):
    if cfg["online_mode"] == "never":
        return False
    if cfg["online_mode"] == "always":
        return True
    try:
        get(cfg["online_check_url"], timeout=3)
        return True
    except Exception:
        return False


def wikipedia(cfg, question, n=3):
    api = cfg["wikipedia_api"]
    try:
        q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": question,
                                    "srlimit": n, "format": "json"})
        titles = [h["title"] for h in json.loads(get(f"{api}?{q}", timeout=8))["query"]["search"]]
        if not titles:
            return []
        q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1,
                                    "exintro": 1, "titles": "|".join(titles), "format": "json"})
        pages = json.loads(get(f"{api}?{q}", timeout=8))["query"]["pages"].values()
    except Exception:
        return []
    out = []
    for p in pages:
        text = (p.get("extract") or "").strip()
        if text:
            url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(p["title"].replace(" ", "_"))
            out.append(Passage(text, p["title"], origin="web", url=url,
                               meta={"source": "Wikipedia (live)", "review_status": "external",
                                     "license": "CC BY-SA"}))
    return out


def search(cfg, question, n=4):
    kind = cfg["web_search"]
    results = []
    try:
        if kind == "ddgs":
            from ddgs import DDGS  # optional dependency
            for _attempt in range(2):  # search back-ends are sometimes briefly unavailable
                try:
                    results = [(r.get("title", ""), r.get("href", ""), r.get("body", ""))
                               for r in DDGS().text(question, safesearch=cfg["safesearch"], max_results=n)]
                    break
                except Exception:
                    results = []
        elif kind == "searxng" and cfg["searxng_url"]:
            level = {"on": 2, "moderate": 1, "off": 0}.get(cfg["safesearch"], 2)
            q = urllib.parse.urlencode({"q": question, "format": "json", "safesearch": level})
            data = json.loads(get(cfg["searxng_url"].rstrip("/") + "/search?" + q, timeout=10))
            results = [(r.get("title", ""), r.get("url", ""), r.get("content", ""))
                       for r in data.get("results", [])[:n]]
    except Exception:
        return []
    return [Passage(body, title, origin="web", url=url if url.startswith("http") else "",
                    meta={"source": "web search", "review_status": "external"})
            for title, url, body in results if body and not body.startswith("http")]
