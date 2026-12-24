# Local evaluation

Run `docker compose exec -T api pytest -qs` after startup. The suite imports three files through FastAPI. It checks expected answer fragments and exact sets of (file ID, timestamp) pairs. All eight cases passed on the recorded run. The two non-answer cases should have no citations.

| Question in session order | Expected evidence or behavior | Uncached ms |
| --- | --- | ---: |
| What does the image say? | Ticket.png, Brighton and Platform 4 | 26.6 |
| What is its dominant color? | Ticket.png, blue | 4.3 |
| What changes in the video? | Departures.mp4, 4 at 00:00 and 7 at 00:04 | 3.0 |
| What color is it at the end? | Departures.mp4, red at 00:04 | 3.7 |
| When is the audio loudest? | Platform.wav, 00:02 | 3.3 |
| Which files mention Brighton? | Ticket.png and both video timestamps | 2.8 |
| Who is the photographer? | Abstain | 3.1 |
| Which one? | Ask for clarification | 2.9 |

On an ARM64 Mac running Docker Desktop, indexing took 3.069 seconds. Median question time was 3.2 ms and the maximum was 26.6 ms. These are single-run FastAPI TestClient wall times with real MongoDB and Redis, excluding container startup, browser rendering and external networking. Each question asserted a cache miss. A repeat checked cache reuse.

Additional tests cover duplicate imports, HTTP range reads, malformed files, missing IDs, empty selection, one-use consent, changed requests, provider failure, chat deletion and invalid citation IDs. The model integration uses the OpenAI SDK with mocked HTTP responses. No paid model calls were measured.

In a separate Chrome run, the video and audio players opened at 4.0 and 2.0 seconds respectively. An external stdio client discovered both MCP tools and retrieved Brighton from the image. Six turns were still available after recreating the API container.

The ticket and departure board are original synthetic fixtures. The WAV is a Sound-generated train horn with two seconds of leading silence. This small set tests known behaviors. It does not estimate general accuracy on unseen recordings, speech, fast motion or complex photographs.
