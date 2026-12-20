"""Configuration: defaults, overridden by librarian.json, overridden by environment variables."""
import json
import os
from pathlib import Path

DEFAULTS = {
    # Services the core talks to over HTTP. Each can be replaced without touching the core.
    "llama_url": "http://127.0.0.1:8080",
    "kiwix_url": "http://127.0.0.1:8090",
    "kiwix_books": [],            # content names to search; empty = every book kiwix-serve offers
    "kiwix_max_articles": 12,     # articles read per question, shared fairly across all books
    # Folders
    "shelf_dir": "shelf",         # your own collections (Markdown with a provenance header)
    "var_dir": "var",             # index, to-review, runner queue, counters
    # Optional citation parsers for special collections, e.g. ["bible"]. See librarian/schemes/.
    "reference_schemes": [],
    # Answering
    "max_passages": 5,
    "passage_chars": 900,
    "strong_coverage": 0.6,       # share of question keywords a passage must contain to answer locally
    "max_tokens": 400,
    "temperature": 0.0,           # deterministic: the same question gets the same answer
    "no_think": True,             # Qwen3: skip the slow "thinking" phase
    # Online behaviour: "auto" (use it when reachable), "never", or "always"
    "online_mode": "auto",
    "online_check_url": "https://www.wikipedia.org/",
    "web_search": "ddgs",         # "ddgs", "searxng" or "none"
    "searxng_url": "",
    "wikipedia_api": "https://en.wikipedia.org/w/api.php",
    "safesearch": "on",
    # Claude escalation (needs ANTHROPIC_API_KEY). Off unless you turn it on.
    "claude_enabled": False,
    "claude_model": "claude-haiku-5-5",
    "claude_daily_limit": 20,
    "claude_first": False,        # True: Claude writes every online answer. False: only when the local model can't.
    # Content safety: questions containing these phrases are refused for every profile.
    "blocked_phrases": [],
    # Profiles: who may use what. "web": False keeps a profile fully offline.
    "profiles": {
        "adult": {"web": True, "claude": True, "books": None},
        "child": {"web": False, "claude": False, "books": None},
        "private": {"web": False, "claude": False, "books": None},
    },
    "default_profile": "adult",
    # Web server
    "host": "127.0.0.1",
    "port": 8000,
}


def load(path=None):
    cfg = json.loads(json.dumps(DEFAULTS))
    path = Path(path or os.environ.get("LIBRARIAN_CONFIG", "librarian.json"))
    if path.exists():
        cfg.update(json.loads(path.read_text()))
    for key, val in DEFAULTS.items():
        env = os.environ.get("LIBRARIAN_" + key.upper())
        if env is None:
            continue
        if isinstance(val, bool):
            cfg[key] = env.lower() in ("1", "true", "yes", "on")
        elif isinstance(val, int):
            cfg[key] = int(env)
        elif isinstance(val, float):
            cfg[key] = float(env)
        elif isinstance(val, (list, dict)):
            cfg[key] = json.loads(env)
        else:
            cfg[key] = env
    cfg["anthropic_api_key"] = os.environ.get("ANTHROPIC_API_KEY", "")
    return cfg
