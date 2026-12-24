# Verification notes

## Requirement coverage

| Requirement | Evidence | Result |
| --- | --- | --- |
| One-command start | Built from a clean source export on Docker Desktop with empty volumes. Both services and both databases passed Compose health checks. | Passed |
| Multiple local files | Imported a PNG, MP4 and WAV together through the browser. Duplicate imports reuse indexed content. | Passed |
| Questions within and across media | Matched the image and two video timestamps for Brighton, then inspected the recording independently. | Passed for measured features |
| Citations | API tests checked exact source sets. Chrome opened the ticket, sought to 00:04 in the video and to 00:02 in the audio. | Passed |
| Conversation | Reversed a follow-up from the end to the beginning of a clip. Compared stored state before and after restarting MongoDB and Redis and rebuilding the API. Seven turns survived. | Passed |
| Next.js and TypeScript | Production build with strict TypeScript. Checked desktop and narrow browser widths down to 320 pixels. | Passed |
| LangGraph decisions | Local evidence search, clarification, insufficient information, confirmation and approved processing have separate graph paths. | Passed |
| Human approval | Canceling leaves history intact. API tests check one-use approvals, changed inputs, stale history and unavailable Redis. | Passed |
| MCP | A separate stdio process discovered both tools, found the ticket and checked the returned answer and source ID. | Passed |
| Cloud model analysis | Mock HTTP responses exercised SDK request serialization, audio timestamps, structured answers, invalid citations and provider failure. | Live service unverified |
| Repeatable samples and evaluation | Samples and tests run with the repository. No service key is required. | Passed |

## Local benchmark

Run `docker compose exec -T api pytest -qs` after starting the app. The tests isolate data with a temporary media directory, unique MongoDB database and separate Redis keys. They do not clear the main workspace.

In a single-stack run on an ARM64 Mac, **17 tests passed**. The three fixtures took **3.934 seconds** to index. The median of eight uncached questions was **3.4 ms** and the maximum was **39.1 ms**. The benchmark checks expected answer fragments and the exact set of (source ID, time) pairs, then repeats a request to verify caching.

| Question in session order | Expected evidence or behavior | Uncached ms |
| --- | --- | ---: |
| What does the image say? | Ticket.png, Brighton and Platform 4 | 39.1 |
| What is its dominant color? | Ticket.png, blue | 4.4 |
| What changes in the video? | Departures.mp4 at 00:00 and 00:04, platforms 4 and 7 | 3.1 |
| What color is it at the end? | Departures.mp4, red at 00:04 | 2.8 |
| When is the audio loudest? | Platform.wav, 00:02 | 3.8 |
| Which files mention Brighton? | Ticket.png and both video timestamps | 3.0 |
| Who is the photographer? | Abstain without inventing a source | 2.8 |
| Which one? | Ask for clarification | 5.3 |

These are in-process FastAPI TestClient wall times including real MongoDB and Redis, excluding browser, container startup and external networking. During a separate run alongside other builds and screen recording, indexing took 24.375 seconds and median question time reached 56.4 ms, with a 493.7 ms maximum. Performance depends on CPU and memory contention.

The original ticket and departure board are synthetic. The WAV uses a Sound-generated train horn with two seconds of leading silence. These fixtures check known behaviors. They do not establish accuracy on arbitrary recordings, objects or speech. OCR sometimes joins adjacent words.

## Additional checks

With the sample set loaded, run `python3 checks/mcp_client.py` from the repository root. This standard-library client adds one question to the current history.

For the optional browser test, use Chrome and Python Playwright on the host. The test expects a fresh, separate project. In a POSIX shell run

```sh
WEB_PORT=3106 API_PORT=8136 docker compose -p framewise-smoke up --build --wait
WEB_PORT=3106 python3 checks/browser.py
WEB_PORT=3106 API_PORT=8136 docker compose -p framewise-smoke down
```

Use a new project name for another clean run. The browser test imports samples and leaves its own history. It does not delete saved work.

For a live cloud check, use a key you control and the example ticket only. Choose OpenAI, ask what destination is printed, review the transfer dialog and approve once if appropriate. Check the answer against the ticket citation. This can incur charges.

Regression coverage also checks before/after timestamps across deduplicated static frames, first and last appearances, possessives/contractions, event-duration and event-specific peak abstention, printed fields, and singular/plural comparisons between a ticket and video frames.
