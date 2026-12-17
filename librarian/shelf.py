"""The local shelf: your own collections as Markdown files with a provenance header,
indexed with SQLite full-text search (built into Python, no extra dependencies).

Body format: passages separated by blank lines. A passage may start with a reference
in square brackets, e.g. "[Rom.8.28] And we know that all things work together...".
"""
import sqlite3
from pathlib import Path

from . import provenance
from .text import Passage, keywords

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY, path TEXT UNIQUE, mtime REAL, meta TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(ref, title, body, doc_id UNINDEXED,
    tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS refs (ref TEXT, doc_id INTEGER, rowid_ INTEGER);
CREATE INDEX IF NOT EXISTS refs_ref ON refs(ref);
"""


class Shelf:
    def __init__(self, shelf_dir, var_dir):
        self.dir = Path(shelf_dir)
        Path(var_dir).mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(Path(var_dir) / "shelf.sqlite", check_same_thread=False)
        self.db.executescript(SCHEMA)

    # ---------- indexing ----------
    def refresh(self):
        """Re-index any shelf file that is new or changed; drop files that disappeared."""
        if not self.dir.exists():
            return 0
        known = {p: (i, m) for i, p, m in self.db.execute("SELECT id, path, mtime FROM docs")}
        changed = 0
        seen = set()
        for f in sorted(self.dir.rglob("*.md")):
            key = str(f)
            seen.add(key)
            mtime = f.stat().st_mtime
            if key in known and known[key][1] == mtime:
                continue
            if key in known:
                self._drop(known[key][0])
            self._add(f, mtime)
            changed += 1
        for key, (doc_id, _) in known.items():
            if key not in seen:
                self._drop(doc_id)
                changed += 1
        self.db.commit()
        return changed

    def _drop(self, doc_id):
        self.db.execute("DELETE FROM passages WHERE doc_id = ?", (doc_id,))
        self.db.execute("DELETE FROM refs WHERE doc_id = ?", (doc_id,))
        self.db.execute("DELETE FROM docs WHERE id = ?", (doc_id,))

    def _add(self, f, mtime):
        meta, body = provenance.parse(f.read_text(encoding="utf-8"))
        import json
        cur = self.db.execute("INSERT INTO docs(path, mtime, meta) VALUES (?,?,?)",
                              (str(f), mtime, json.dumps(meta.__dict__)))
        doc_id = cur.lastrowid
        title = meta.title or f.stem
        for chunk in body.split("\n\n"):
            chunk = chunk.strip()
            if not chunk or chunk.startswith("#"):
                continue
            ref = ""
            if chunk.startswith("[") and "]" in chunk[:40]:
                ref, chunk = chunk[1:chunk.index("]")], chunk[chunk.index("]") + 1:].strip()
            text = " ".join(chunk.split())
            rid = self.db.execute("INSERT INTO passages(ref, title, body, doc_id) VALUES (?,?,?,?)",
                                  (ref, title, text, doc_id)).lastrowid
            if ref:
                self.db.execute("INSERT INTO refs VALUES (?,?,?)", (ref.lower(), doc_id, rid))

    # ---------- lookup ----------
    def _meta(self, doc_id):
        import json
        row = self.db.execute("SELECT meta FROM docs WHERE id = ?", (doc_id,)).fetchone()
        return json.loads(row[0]) if row else {}

    def by_ref(self, refs):
        """Exact lookup. refs are OSIS ids ("Rom.8.28") or chapter prefixes ("Ps.23.")."""
        out = []
        for r in refs:
            if r.endswith("."):
                rows = self.db.execute(
                    "SELECT p.rowid, p.ref, p.title, p.body, p.doc_id FROM refs r JOIN passages p "
                    "ON p.rowid = r.rowid_ WHERE r.ref LIKE ? ORDER BY p.rowid LIMIT 60", (r.lower() + "%",)).fetchall()
            else:
                rows = self.db.execute(
                    "SELECT p.rowid, p.ref, p.title, p.body, p.doc_id FROM refs r JOIN passages p "
                    "ON p.rowid = r.rowid_ WHERE r.ref = ?", (r.lower(),)).fetchall()
            for _, ref, title, body, doc_id in rows:
                out.append(Passage(body, title, ref=ref, origin="shelf", score=1.0, meta=self._meta(doc_id)))
        return out

    def weights(self, keys):
        """Inverse document frequency per keyword: rare words weigh more."""
        import math
        n = max(self.db.execute("SELECT count(*) FROM passages").fetchone()[0], 1)
        out = {}
        for k in keys:
            try:
                df = self.db.execute("SELECT count(*) FROM passages WHERE passages MATCH ?", (f'"{k}"*',)).fetchone()[0]
            except sqlite3.OperationalError:
                df = 0
            out[k] = math.log((n + 1) / (df + 1)) + 1.0
        return out

    def refs_in(self, question, limit=20):
        """Any stored reference that appears word for word in the question (5+ characters)."""
        rows = self.db.execute(
            "SELECT DISTINCT ref FROM refs WHERE length(ref) >= 5 AND instr(?, ref) > 0 "
            "ORDER BY length(ref) DESC LIMIT ?", (question.lower(), limit)).fetchall()
        found = []
        for (r,) in rows:   # keep the longest match; drop refs contained in one already found
            if not any(r in f for f in found):
                found.append(r)
        return self.by_ref(found)

    def search(self, question, limit=8):
        keys = keywords(question)
        if not keys:
            return []
        query = " OR ".join(f'"{k}"*' for k in keys)
        rows = self.db.execute(
            "SELECT ref, title, body, doc_id, bm25(passages) FROM passages WHERE passages MATCH ? "
            "ORDER BY bm25(passages) LIMIT ?", (query, limit * 8)).fetchall()
        return [Passage(body, title, ref=ref, origin="shelf", meta=self._meta(doc_id))
                for ref, title, body, doc_id, _ in rows]

    def count(self):
        return self.db.execute("SELECT count(*) FROM docs").fetchone()[0], \
            self.db.execute("SELECT count(*) FROM passages").fetchone()[0]
