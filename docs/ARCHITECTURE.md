# Architecture

## Principle: a thin core with swappable services

The Librarian core is the only substantial code in this project. Everything heavy — the model, the
encyclopedia, web search — runs as a separate program that the core reaches over HTTP. Any of them can
be upgraded, moved to another machine, or replaced without changing the core, and no outside code is
imported into it (which also keeps licensing simple).

| Service | Default | Interface | Replaceable by |
|---|---|---|---|
| Local model | llama.cpp `llama-server` + Qwen3 1.7B | OpenAI-compatible `/v1/chat/completions` | Ollama, any compatible server, a bigger model |
| Encyclopedia | `kiwix-serve` + ZIM files | `/search`, `/suggest`, `/content` | another kiwix instance on the network |
| Own collections | `shelf/` Markdown + SQLite FTS5 | files on disk | any folder of Markdown |
| Web search | ddgs (optional) | Python library | SearXNG JSON API, none |
| Strong model | Claude Messages API (optional, off by default) | HTTPS | none (stay local) |

## What happens to a question

1. **Policy.** The profile decides which books may be searched and whether the internet may be used.
   Blocked phrases are refused.
2. **Exact references.** If the question names a reference stored on the shelf (e.g. "Water Guide
   §2.1", "Article 12", "Confessions, Book I, para. 1"), a quotation request is answered with the stored
   text directly. No model is involved, so the quotation cannot be wrong. Optional *reference schemes*
   (`librarian/schemes/`) teach the core extra citation styles; the included Bible scheme turns
   "1 Cor 13:4-7" into the stored verse ids.
3. **Retrieve.** The core searches the shelf (SQLite full-text search) and every allowed Kiwix book
   (title suggestions for names, plus full-text search), then scores each paragraph by how many of the
   question's keywords it contains, weighting rare words more and rewarding keywords that sit together
   in one sentence. Phrases in quotation marks get a large bonus.
4. **Route.**
   - Offline and nothing relevant → say so honestly and queue the question for the runner.
   - Online (and allowed) → add live Wikipedia and web results; reviewed shelf passages get a small
     preference over unreviewed web text.
5. **Answer.** The chosen engine receives numbered passages and strict rules: answer only from them,
   cite `[n]`, quote exactly, reply `NOT_IN_SOURCES` if they don't cover it.
6. **Check.** Citations must refer to given sources; any quotation of five or more words must appear
   in a source; a substantive answer must cite something. One retry with the problems spelled out; then
   — if online and allowed — Claude gets the same sources; otherwise the Librarian declines.
7. **Label.** The trail lists where the answer came from, which engine wrote it, the date, and each
   source's review badge.
8. **File.** Answers that used web sources or Claude are written to `var/to-review/` with a provenance
   header (`review_status: unreviewed`, `author: ai-generated`). A person approves them into the shelf.

## Files and folders

```
librarian/        the core (Python standard library only)
  core.py         routing, retrieval, checking, labelling
  shelf.py        your collections: Markdown → SQLite FTS5 index
  kiwix.py        kiwix-serve client
  models.py       local model and Claude clients, the shared prompt
  verify.py       citation and quotation checks
  web.py          online detection, live Wikipedia, ddgs / SearXNG
  schemes/        optional reference schemes (bible.py is an example)
  provenance.py   the provenance header
  files.py        to-review, runner queue, anonymous counters
  server.py       web page, JSON API, voice and OpenAI-compatible endpoints
  voice.py        spoken-style answers (no citation numbers, one sentence of trail)
tools/            importers: any text/Markdown file; examples for Gutenberg books and the KJV
eval/             end-to-end questions (general set + example collections); add your community's own
tests/            unit tests (no model or network needed)
shelf/            your documents (not in git by default)
var/              index, to-review, runner-queue, counters (not in git)
```

## Hardware

Measured on a 2-core x86 machine (similar to a Chromebook running Debian natively):

| Process | Peak memory |
|---|---|
| llama-server, Qwen3 1.7B Q4, 3,072-token context, 1 slot | ~2.2 GB (includes the mapped model file) |
| kiwix-serve with two Wikipedia selections | ~0.15 GB |
| Librarian core | ~0.04 GB |

Use `-np 1` with llama-server on 4 GB machines; the default of several parallel slots multiplies memory.

## Integrating with other front ends

`POST /api/ask` is the main contract; `GET /api/speak` and the OpenAI-compatible `/v1/chat/completions`
serve voice and chat front ends (see INTEGRATIONS.md). A front end such as local-library can call it, or the core's
`Librarian.ask()` can be imported directly. The planned local-library integration replaces its
tool-calling answer step with this search-first one, which is what small models need.
