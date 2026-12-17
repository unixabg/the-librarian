# The provenance header

Every document on the shelf starts with a short header that records where it came from, who checked it,
and when it should be checked again. The Librarian shows this information next to every answer.

```yaml
---
title: Confessions (Augustine, tr. E. B. Pusey)
source: Project Gutenberg ebook #3296
source_url: https://www.gutenberg.org/ebooks/3296
license: Public domain (US)
review_status: reviewed
reviewed_by: J. Smith
reviewed_on: 2026-12-15
freshness: evergreen
review_by:
author: human
---
```

## Fields

| Field | Required | Values / meaning |
|---|---|---|
| `title` | yes | Shown in citations |
| `source` | yes | Where the text came from (publisher, collection, ebook number, URL owner) |
| `source_url` | recommended | Link to the original |
| `license` | yes | Your right to hold and share it: "Public domain (US)", "CC BY-SA 4.0", "Used with permission"… |
| `review_status` | yes | `unreviewed`, `reviewed`, `peer-confirmed`, `disputed`, `expired` |
| `reviewed_by` | when reviewed | Person (or library) who checked the text against its source |
| `reviewed_on` | when reviewed | ISO date |
| `freshness` | yes | `evergreen` (Scripture, classics), `slow` (reference), `fast` (medicine, law, technology), `live` (news — don't store) |
| `review_by` | for `fast`/`slow` | ISO date; after it, the status is shown as **expired** until re-checked |
| `author` | yes | `human`, `ai-assisted`, `ai-generated` |

Any other `key: value` lines are kept as extra metadata (the to-review files add `question` and `created`).

## Review statuses

| Status | Meaning | Shown as |
|---|---|---|
| `unreviewed` | Nobody has checked it yet | Not yet reviewed |
| `reviewed` | A person compared it with its source | Reviewed by *name*, *date* |
| `peer-confirmed` | Independently confirmed by reviewers at another library | Peer-confirmed |
| `disputed` | Reviewers disagree; both positions should be on the shelf with their sources | Disputed |
| `expired` | Past `review_by` | Review expired |

"Reviewed" means the text and its citations are accurate to the source. It does not mean every reader
agrees with the source's interpretation — on contested questions, keep the range of views on the shelf.

## Body format

Passages separated by blank lines. A passage may begin with a reference in square brackets, which is
used for exact lookup and shown in citations:

```
[Rom.8.28] And we know that all things work together for good...

[Confessions, Book I, para. 1] Great art Thou, O Lord...
```

Scripture uses OSIS references (`Gen.1.1`, `1Cor.13.4`, `Ps.23.1`) so translations line up.
Lines starting with `#` are headings and are not indexed.

## The review workflow

1. New material arrives in `var/to-review/` (from the web, Claude, the runner, or a person).
2. A reviewer checks each claim against its source and fixes or deletes what is wrong.
3. They set `review_status`, `reviewed_by`, `reviewed_on` (and `review_by` for fast-changing topics).
4. They move the file into `shelf/`. The Librarian picks it up on the next question.
