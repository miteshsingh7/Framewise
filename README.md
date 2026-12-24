# Framewise

Ask about local images, videos and audio, then open a citation to check the original evidence. [Watch the one-minute demo](demo.mp4).

## Run

Start Docker Desktop or Docker Engine with Compose v2. From this directory run

```sh
docker compose up --build
```

Open [Framewise](http://127.0.0.1:3000) once the API and web service are ready. The first build downloads packages and model weights. No account or key is needed for local use. [FastAPI docs](http://127.0.0.1:8123/docs) list the endpoints.

Choose **Load sample files**. Ask “Which files mention Brighton?”, “What changes in the video?”, then “What color is it at the end?” Open the 00:04 citation. Try “When is the audio loudest?” and “Who is the photographer?” Use **Clear chat** to see the approval flow. Close the dialog to keep the history.

## How it works

- Next.js and TypeScript send selected files to FastAPI on loopback. A local Docker volume holds originals and previews. A content hash avoids indexing duplicates. No object storage is used.
- FFmpeg samples video every two seconds. Similar frames share evidence. RapidOCR extracts text, Pillow estimates the dominant color, and NumPy measures mean-square audio energy in half-second windows. MongoDB stores evidence and chat turns. Redis caches local answers for 30 minutes using the selection, question and recent context.
- LangGraph routes questions to clarification, evidence search, optional model analysis or approval. Local rules match source types, visible words, timestamps, colors and audio measurements. Follow-ups reuse recent citations. Missing evidence triggers abstention. The API resolves citations to file IDs and times. The browser uses range requests for playback.
- Clearing chat and sending data to a model require a single-use Redis token bound to the request and recent context. It expires after two minutes. Clearing chat retains media and derived evidence. Cached answers expire separately.

### Optional model analysis

Set `OPENAI_API_KEY` in the environment before starting Compose or in an untracked root `.env` file. Click **Local** in the composer to switch modes. After approval, Whisper transcribes up to 60 seconds of audio per file. GPT-4o mini receives transcript segments, up to six sampled images per file, filenames, the question and up to three recent exchanges. Model use incurs charges and sends data to OpenAI. Invalid citation IDs cause abstention. The default local path makes no model API requests.

### External MCP client

Use this stdio configuration with the stack running. Replace the file path with the absolute path to this checkout’s Compose file.

```json
{
  "mcpServers": {
    "framewise": {
      "command": "docker",
      "args": ["compose", "-f", "/absolute/path/to/Framewise/compose.yaml", "exec", "-T", "api", "python", "bridge.py"]
    }
  }
}
```

Call `list_media`, then `ask_media` with a question and an array of returned IDs named `ids`. The bridge shares local history and exposes no cloud or approval parameter. Refresh the web app to see MCP turns.

## Evaluation

With the stack running, execute `docker compose exec -T api pytest -qs`. Tests use temporary media, a unique MongoDB database and separate Redis keys. See [results and expected evidence](EVALUATION.md).

## Boundaries

This is one trusted local workspace without authentication. Keep the ports on loopback. The UI restores the latest 80 turns. Stop with `docker compose down` to retain data. Adding `-v` permanently removes this project’s stored media and database.

Select up to eight files, 40 MiB each. Supported extensions are JPG, JPEG, PNG, WebP, MP4, WebM, WAV, MP3, FLAC, OGG and M4A. Browser playback depends on codecs. Only the first minute is indexed. Short events may fall between frames. Local analysis cannot identify arbitrary objects or transcribe speech. OCR may merge words, and the local search returns matching excerpts for some questions. Model citations establish source identity without proving every claim.
