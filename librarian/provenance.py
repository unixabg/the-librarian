"""The provenance header: the small block at the top of every shelf document that records
where it came from, who checked it, and when it should be checked again.

    ---
    title: Romans (King James Version)
    source: Project Gutenberg #10
    source_url: https://www.gutenberg.org/ebooks/10
    license: Public domain
    review_status: reviewed            # unreviewed | reviewed | peer-confirmed | disputed | expired
    reviewed_by: J. Smith
    reviewed_on: 2026-12-15
    freshness: evergreen               # evergreen | slow | fast | live
    review_by:                         # date after which it counts as expired
    author: human                      # human | ai-assisted | ai-generated
    ---

See docs/PROVENANCE.md for the full specification.
"""
import datetime as dt
from dataclasses import dataclass, field

STATUSES = ("unreviewed", "reviewed", "peer-confirmed", "disputed", "expired")
BADGE = {
    "unreviewed": "Not yet reviewed",
    "reviewed": "Reviewed",
    "peer-confirmed": "Peer-confirmed",
    "disputed": "Disputed",
    "expired": "Review expired",
}


@dataclass
class Meta:
    title: str = ""
    source: str = ""
    source_url: str = ""
    license: str = ""
    review_status: str = "unreviewed"
    reviewed_by: str = ""
    reviewed_on: str = ""
    freshness: str = "slow"
    review_by: str = ""
    author: str = "human"
    extra: dict = field(default_factory=dict)

    def effective_status(self, today=None):
        """A reviewed document becomes 'expired' once its review_by date has passed."""
        today = today or dt.date.today().isoformat()
        if self.review_by and self.review_by < today and self.review_status in ("reviewed", "peer-confirmed"):
            return "expired"
        return self.review_status if self.review_status in STATUSES else "unreviewed"


def parse(text):
    """Split a document into (Meta, body). Documents without a header get an 'unreviewed' Meta."""
    meta = Meta()
    if not text.startswith("---"):
        return meta, text
    end = text.find("\n---", 3)
    if end == -1:
        return meta, text
    for line in text[3:end].splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.split(" #")[0].strip().strip('"')
        if hasattr(meta, key) and key != "extra":
            setattr(meta, key, val)
        elif key:
            meta.extra[key] = val
    return meta, text[end + 4:].lstrip("\n")


def render(meta, body):
    fields = ["title", "source", "source_url", "license", "review_status", "reviewed_by",
              "reviewed_on", "freshness", "review_by", "author"]
    lines = ["---"] + [f"{f}: {getattr(meta, f)}" for f in fields]
    lines += [f"{k}: {v}" for k, v in meta.extra.items()]
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body.strip() + "\n"
