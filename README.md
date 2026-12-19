# The Librarian

**A small, trustworthy library assistant for places with poor or no internet.**
It answers questions from whatever you put on its shelves — an offline Wikipedia, health and farming
guides, school materials, manuals, local records, religious texts, anything you have the right to keep —
runs on a 4 GB machine, and tells you where every answer came from. It has no built-in subject: your
collections decide what it knows.

> Every answer shows its trail:
> *From the local library · answered by local model · 2026-12-15 · Sources: Water Guide §2.1 (Reviewed by J. Smith, 2026-12-01)*

When a connection is available it can also search the web (and, if you allow it, ask Claude),
and it files what it learns for a person to review before it joins the shelves. When there is no
connection, it answers from what it has and saves the rest for later.

![The Librarian answering a question from the shelf](docs/screenshot.png)

## Status

Prototype (v0.1). Tested on a 2-core machine with Qwen3 1.7B: about 2.2 GB of memory for the model,
answers in 2–30 seconds, exact quotations of referenced passages in under a second. Passes its general
test set (encyclopedia questions, a how-to book, an unanswerable question) and an example collection
of historical religious texts. See [Limitations](#limitations).

## Why it exists

Small AI models that fit on cheap hardware make things up: in testing, one confidently invented a
quotation and two others gave different wrong locations for a well-known passage. The Librarian fixes
this with three rules:

1. **Look it up, don't remember it.** Every answer is written from passages found on the shelves.
2. **Check before showing.** Citations must point to real sources; quotations must appear word for word.
   When a question names a stored reference (a section, a clause, a verse), the text is quoted straight
   from the shelf, with no model involved.
3. **Show the trail.** Every answer says where it came from, who reviewed the source, and when.

## How it fits together

```
 Browsers (any device on the network)
        │
        ▼
 ┌────────────────────── library server (Debian) ──────────────────────┐
 │  Librarian core  ── this repository, ~1,200 lines of Python,        │
 │   (route · retrieve · check · label · file)   standard library only │
 │      │             │                │                │              │
 │  llama-server   kiwix-serve      shelf/          var/to-review/     │
 │  (llama.cpp)    (Wikipedia etc.) (your Markdown)  var/runner-queue/ │
 └──────┼──────────────────────────────────────────────────────────────┘
        ▼ when a connection exists (optional)
   live Wikipedia · web search (ddgs / SearXNG) · Claude API
```

The core talks to every service over HTTP, so each can be upgraded or replaced on its own.
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start (Debian / Ubuntu)

```bash
git clone <this repository> librarian-src && cd librarian-src
bash scripts/install-debian.sh        # builds llama.cpp, downloads the model and sample content
~/librarian/start.sh                  # starts everything
# open http://localhost:8000
```

The installer downloads Qwen3 1.7B (~1.1 GB) and a small Wikipedia selection (~300 MB), and imports one
public-domain book (*The Elements of Style*) as a worked example of a shelf document. Choose another
starting point with `SAMPLE_SHELF=none` (empty shelf) or `SAMPLE_SHELF=scripture` (an example collection
of historical religious texts with Bible-reference parsing turned on).

### Which machine?

The model needs a CPU with AVX2 (Intel Core 4th generation / Haswell, 2013, or newer; most AMD Ryzen).
Low-power chips without it, such as the Celeron N4000 series in many Chromebooks, can take over ten
minutes per answer; use those as clients that open the Librarian on a faster machine
(`start.sh --host 0.0.0.0 --port 8001`). The installer warns when the CPU lacks AVX2.

With an NVIDIA graphics card (driver installed, `nvidia-smi` working), install with

```bash
GPU=cuda bash scripts/install-debian.sh
```

This builds llama.cpp with CUDA, uses the larger Qwen3 8B model (~5 GB; needs about 7 GB of graphics
memory, so an 8 GB card such as an RTX 3060 or 3070) and answers in seconds. On Debian, the contrib and
non-free sections must be enabled for the CUDA packages. Pick another model with `MODEL_SIZE=0.6B`,
`1.7B`, `4B` or `8B`.

### Command line

```bash
python3 -m librarian ask "When was the Battle of Hastings?"
python3 -m librarian status
python3 -m librarian queue          # questions waiting for a connection
python3 -m librarian run-queue      # answer them once online
```

### API and other front ends

`POST /api/ask` with `{"question": "...", "profile": "adult"}` returns the answer, numbered sources with
review badges, the trail, and a status (`answered`, `not-on-shelves`, `refused`). `GET /api/status`
reports what is connected.

The Librarian can also be the brain behind other programs:

- **Voice:** `GET /api/speak?q=...` returns a short spoken-style answer. With
  [akin-assistant](https://github.com/unixabg/akin-assistant) it becomes a talking robot on a Chromebook
  — no changes to akin needed.
- **Any OpenAI-compatible client:** `POST /v1/chat/completions` (model `librarian`).

Setup and notes: [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).

## Your shelves

Put Markdown files in `shelf/`. Each starts with a **provenance header**
([docs/PROVENANCE.md](docs/PROVENANCE.md)) and holds passages separated by blank lines; a passage may
start with a reference in brackets, which people can then ask for by name:

```markdown
---
title: Safe Drinking Water Guide
source: District health office, 2025
license: Used with permission
review_status: reviewed
reviewed_by: J. Smith
reviewed_on: 2026-12-01
freshness: slow
review_by: 2027-12-01
---

[Water Guide §2.1] Boil water at a rolling boil for at least one minute before drinking...
```

Add any text or Markdown document with one command:

```bash
python3 tools/import_text.py guide.txt shelf/health/water-guide.md --title "Safe Drinking Water Guide" \
    --source "District health office, 2025" --license "Used with permission" --refs "Water Guide"
```

Add Kiwix ZIM files (Wikipedia, Wiktionary, Wikisource, Stack Exchange, medical and how-to
collections…) to `~/librarian/zim/`. Collections with their own citation style can add a small
**reference scheme** (see `librarian/schemes/`; a Bible scheme is included as an example) so that,
for example, "1 Cor 13:4-7" finds the stored verses.

## Configuration

Put the settings you want to change in `librarian.json` in this folder; anything left out keeps its
default. `librarian.example.json` lists every setting with its default, and `librarian/config.py`
explains each one. Any setting can also be given as an environment variable, such as
`LIBRARIAN_MAX_PASSAGES=8`. Restart the Librarian after changing them. Highlights:

| Setting | Default | Meaning |
|---|---|---|
| `max_passages` | `5` | Passages the model reads per question; a GPU can take 8 or more |
| `passage_chars` | `900` | Length of each passage in characters; with a GPU, 1200 works well |
| `online_mode` | `auto` | `auto` uses the internet when reachable; `never` keeps everything local; `always` skips the check |
| `web_search` | `ddgs` | `ddgs`, `searxng` (set `searxng_url`) or `none`; safe search is on |
| `claude_enabled` | `false` | Let Claude answer when the local model can't (needs `ANTHROPIC_API_KEY`) |
| `claude_daily_limit` | `20` | Spending guard |
| `profiles` | adult / child / private | `child` and `private` never go online |
| `blocked_phrases` | `[]` | Questions containing these are refused |
| `reference_schemes` | `[]` | Optional citation parsers for special collections, e.g. `["bible"]` |

## Privacy

Questions asked offline never leave the machine. Online questions go to the search services (and Claude,
if enabled) — the `private` profile prevents that. Logs never record question text; `var/counters.json`
keeps anonymous counts only.

## Limitations

- A 1.7B model is a careful reader, not a deep thinker. It sometimes refuses answerable questions, and
  it struggles with "does X exist?" questions whose honest answer is "no" (it tends to say the sources
  don't answer). Claude escalation handles these when online.
- Retrieval is keyword-based. It works well for names and topics, less well for questions phrased very
  differently from the source text.
- Review status is only as good as your reviewers. "Reviewed" means a person checked the source text,
  not that everyone agrees with its interpretation.

## Roadmap

- **0.2** — integrate as a "search-first" answer mode for [local-library](https://github.com/slastra/local-library)'s
  front end; Kiwix full-text index tuning; reviewer tool for `var/to-review/`.
- **0.3** — the runner: export the question queue to USB, answer it on any connected machine, import the
  return package.
- **0.4** — freshness tiers with automatic expiry and re-checking; peer review shared between libraries.
- Later — packaging for Internet-in-a-Box, Kolibri channels for curated collections.

## Built on

[llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT), [kiwix-tools](https://github.com/kiwix/kiwix-tools)
(GPL-3.0, used as a separate service), [ddgs](https://github.com/deedy5/ddgs) (MIT, optional),
[Qwen3](https://huggingface.co/Qwen) models; sample content from Project Gutenberg and Wikipedia via Kiwix (CC BY-SA).
Ideas borrowed (not code) from kiwix-rag, Loki/OpenFactVerification, LOCKSS and Kolibri.

## License

MIT — see [LICENSE](LICENSE). Content on your shelves keeps its own license, recorded in each header.
