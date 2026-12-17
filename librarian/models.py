"""Answer engines. Both take the same numbered sources and the same rules.

- Local: llama-server (llama.cpp) through its OpenAI-compatible API.
- Claude: Anthropic's Messages API, used only when allowed, online, and under the daily limit.
"""
import re

from .net import post_json

SYSTEM = (
    "You are the Librarian, a careful research assistant for a community library. "
    "Answer ONLY from the numbered sources provided. Put the source number in square brackets "
    "after each claim, like [1]. Each source is labelled with its title and reference "
    "(for example a book, chapter or verse); use these labels when asked where something is. "
    "Quote at most one short sentence, copied exactly from the source. "
    "If the sources say that something does not exist or is a misattribution (for example, that a "
    "saying is not in the Bible), report that plainly and cite the source; that is an answer. "
    "If the sources do not contain the answer at all, reply with exactly: NOT_IN_SOURCES. "
    "Be clear and brief (under 120 words). Do not use outside knowledge."
)
NOT_FOUND = "NOT_IN_SOURCES"


def build_prompt(question, passages, chars):
    blocks = []
    for i, p in enumerate(passages, 1):
        blocks.append(f"[{i}] {p.label()}\n{p.text[:chars]}")
    return "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


def _clean(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    return text.strip()


class Local:
    name = "local model"

    def __init__(self, cfg):
        self.url = cfg["llama_url"].rstrip("/") + "/v1/chat/completions"
        self.cfg = cfg

    def available(self):
        try:
            from .net import get
            get(self.cfg["llama_url"].rstrip("/") + "/health", timeout=3)
            return True
        except Exception:
            return False

    def answer(self, question, passages):
        user = build_prompt(question, passages, self.cfg["passage_chars"])
        if self.cfg.get("no_think"):
            user += " /no_think"
        r = post_json(self.url, {
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            "temperature": self.cfg["temperature"], "max_tokens": self.cfg["max_tokens"],
        }, timeout=600)
        return _clean(r["choices"][0]["message"]["content"])


class Claude:
    name = "Claude"
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, cfg):
        self.cfg = cfg

    def usable(self):
        return bool(self.cfg.get("claude_enabled") and self.cfg.get("anthropic_api_key"))

    def answer(self, question, passages):
        user = build_prompt(question, passages, self.cfg["passage_chars"] * 2)
        r = post_json(self.URL, {
            "model": self.cfg["claude_model"], "max_tokens": 600, "system": SYSTEM,
            "messages": [{"role": "user", "content": user}],
        }, timeout=120, headers={"x-api-key": self.cfg["anthropic_api_key"],
                                 "anthropic-version": "2023-06-01"})
        return _clean("".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text"))
