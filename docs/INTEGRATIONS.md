# Connecting other front ends

The Librarian is the library and the judgement; other programs can be its face and voice. It offers
two connection points, both over plain HTTP, so nothing has to be merged:

| Endpoint | Use it for |
|---|---|
| `GET /api/speak?q=...&profile=...` | Voice front ends. Returns `{"answer": "...", "status", "route", "trail", "sources"}` where `answer` is short, has no citation numbers, and ends with one spoken sentence naming the source. |
| `POST /v1/chat/completions` | Anything that can talk to an OpenAI-compatible model. Model `librarian` returns the written answer with its trail; any other model name returns the spoken style. Previous turns are ignored: every answer stands on its own sources. |

Both send `Access-Control-Allow-Origin: *`, so a page served from another port or machine can call them.

## akin-assistant (voice robot for Chromebooks)

[akin-assistant](https://github.com/unixabg/akin-assistant) gives the Librarian ears, a voice and a
face: wake word, listening, speech, and an animated robot. No changes to akin are needed.

1. Start the Librarian so other machines can reach it, on a port that doesn't clash with akin-server
   (both default to 8000):

   ```bash
   ~/librarian/start.sh --host 0.0.0.0 --port 8001
   ```

2. Start akin as usual (`python3 akin-server.py`) and open its page on the Chromebook.

3. In akin's **⚙ Settings → Provider**, choose one:

   - **Custom URL** (recommended)
     Request URL: `http://LIBRARIAN-IP:8001/api/speak?q={query}`
     Answer field: `answer`
     Source field: `trail` (akin 2.10.0 or later; shows the full trail under each answer)
     Add `&profile=child` (or `private`) to the URL to keep that robot fully offline and on approved shelves.
   - **Local AI**
     Address: `http://LIBRARIAN-IP:8001` — leave the model blank. Akin 2.10.0 and later show the
     trail under each answer automatically.

Akin then speaks answers such as:

> "The Battle of Hastings took place on 14 October 1066. Source: Battle of Hastings, from the library's shelves."

Tested in Chromium with akin-assistant 2.9.0 and 2.10.0, using both providers.

Notes
- **HTTPS.** Browsers only allow the microphone on `https://` pages or `localhost`, and an `https://`
  page cannot call an `http://` Librarian. If akin is served over HTTPS, put the Librarian behind the
  same HTTPS proxy (for example Caddy), or run both on the Chromebook itself via `localhost`.
- **Licences.** akin-assistant is GPL-3.0 and the Librarian is MIT. They run as separate programs that
  talk over HTTP, so neither changes the other's licence. Copying code between them would.
- **Privacy.** Akin's camera snapshots and conversation logs stay with akin-server; the Librarian only
  receives the question text. Questions the Librarian couldn't answer offline go to its runner queue.
- **Source label.** Before akin 2.10.0, answers are labelled "source: Custom service" or "Local AI";
  the real source is still in the spoken sentence. From 2.10.0 the trail is shown under each answer
  and saved in akin's conversation log.

## Other OpenAI-compatible clients

local-library, Open WebUI, LM Studio's chat, or scripts using an OpenAI SDK: set the base URL to
`http://LIBRARIAN-IP:8001/v1`, any API key, and model `librarian` for written answers with citations.
