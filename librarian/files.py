"""Plain folders and files, so people can inspect and fix everything by hand.

var/to-review/     new material waiting for a person to approve it (Markdown + provenance header)
var/runner-queue/  questions that could not be answered offline, waiting for a connection
var/counters.json  anonymous counts: what was asked, what failed (no names, no questions text)
"""
import datetime as dt
import hashlib
import json
import threading
from pathlib import Path

from . import provenance

_lock = threading.Lock()


class Files:
    def __init__(self, var_dir):
        self.var = Path(var_dir)
        self.review = self.var / "to-review"
        self.queue = self.var / "runner-queue"
        for d in (self.review, self.queue):
            d.mkdir(parents=True, exist_ok=True)
        self.counters_path = self.var / "counters.json"

    @staticmethod
    def _id(text):
        return hashlib.sha1(text.encode()).hexdigest()[:10]

    def file_for_review(self, question, answer, used, route, engine):
        now = dt.datetime.now().isoformat(timespec="seconds")
        meta = provenance.Meta(
            title=question[:80], source=f"{route} via {engine}", source_url="",
            license="see sources", review_status="unreviewed", freshness="fast",
            author="ai-generated" if engine else "human")
        meta.extra = {"question": question.replace("\n", " "), "created": now}
        lines = [f"**Question:** {question}", "", f"**Answer ({engine}, {now}):**", "", answer, "", "**Sources:**"]
        for n, p in used:
            lines.append(f"- [{n}] {p.label()} — {p.url or p.meta.get('source', '')}")
        lines += ["", "<!-- Reviewer: check each claim against its source, then set review_status, "
                  "reviewed_by and reviewed_on above and move this file into the shelf. -->"]
        path = self.review / f"{dt.date.today().isoformat()}-{self._id(question + now)}.md"
        path.write_text(provenance.render(meta, "\n".join(lines)), encoding="utf-8")
        return path

    def queue_question(self, question, reason):
        item = {"id": self._id(question), "question": question, "reason": reason,
                "queued": dt.datetime.now().isoformat(timespec="seconds")}
        path = self.queue / f"{item['id']}.json"
        if not path.exists():
            path.write_text(json.dumps(item, indent=2), encoding="utf-8")
        return path

    def queued(self):
        return [json.loads(p.read_text()) for p in sorted(self.queue.glob("*.json"))]

    def done(self, item_id):
        p = self.queue / f"{item_id}.json"
        if p.exists():
            p.unlink()

    # ---------- anonymous counters ----------
    def bump(self, *keys):
        with _lock:
            data = json.loads(self.counters_path.read_text()) if self.counters_path.exists() else {}
            for k in keys:
                data[k] = data.get(k, 0) + 1
            self.counters_path.write_text(json.dumps(data, indent=2, sort_keys=True))

    def counters(self):
        return json.loads(self.counters_path.read_text()) if self.counters_path.exists() else {}

    def claude_calls_today(self):
        return self.counters().get(f"claude:{dt.date.today().isoformat()}", 0)
