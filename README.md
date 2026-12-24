# Framewise

Review images, videos and audio side by side with cited answers. [Watch the demo](demo.mp4) · [Read the evaluation](EVALUATION.md)

## Run locally

With Docker Desktop or Docker Engine and Compose v2 running, open a terminal in this directory and run

```sh
docker compose up --build
```

Open [Framewise](http://127.0.0.1:3000) when the web service starts. The first build needs internet access for dependencies. No API key is required for local analysis. If a port is occupied, set `WEB_PORT` or `API_PORT` in an untracked root `.env`, then rebuild. Defaults are 3000 and 8123.

Select **Try sample files**. Ask “Which files mention Brighton?” and open the ticket citation. Ask “What changes in the video?” and check 00:04. Follow up with “What color is it at the end?” For the recording, ask “When is the audio loudest?”

Click a filename to preview it. Checkboxes determine which files the agent can use. **Clear chat** asks for confirmation and keeps the media. Run `docker compose down` to stop while preserving data.

## Design

- **Next.js and TypeScript** provide the viewer, source list and question history. A citation seeks directly to a time or opens the original image.
- **FastAPI** copies media to a local volume. A content hash avoids duplicate indexing. FFmpeg samples video every two seconds. RapidOCR reads visible text, Pillow estimates the dominant color and NumPy measures audio power in half-second windows.
- **LangGraph** routes a question to local evidence search, clarification, approved model analysis or a confirmed history action. Local search separates the operation from file and time filters so follow-ups can change one detail. Missing evidence produces an abstention.
- **MongoDB** persists evidence and conversations. **Redis** caches local answers for 30 minutes and issues single-use approval tokens bound to the request and conversation revision. Tokens expire after two minutes.

### Optional OpenAI mode

For speech transcription and open-ended visual questions, set `OPENAI_API_KEY` in the shell or untracked root `.env` before starting Compose. Switch **Local** to **OpenAI** in the composer. Each request requires approval and can incur charges.

Whisper receives up to one minute of audio per file. GPT-4o mini receives transcript segments, up to six sampled frames per file, source labels, the question and up to three relevant exchanges. The server validates returned evidence IDs. No cloud storage bucket is used. The model provider receives this data only in approved cloud mode.

### External MCP access

With Compose running, configure a stdio client using the absolute path to this checkout. Include any custom Compose project name or port environment used at launch.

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

Call `list_media` then `ask_media` with a question and an `ids` array. This local-only bridge shares history and exposes no approval or cloud parameter. Reload the UI to see MCP turns.

## Tests and limits

Run `docker compose exec -T api pytest -qs` for the repeatable evaluation. See [evaluation details](EVALUATION.md) for browser and MCP checks. [API documentation](http://127.0.0.1:8123/docs) is available locally.

This is a single trusted workspace without user authentication. Keep the ports on loopback. The UI restores 80 recent turns. Use up to eight files per selection, 40 MiB each. Supported formats include JPEG, PNG, WebP, MP4, WebM, WAV, MP3, FLAC, OGG and M4A. Browser playback depends on codec support.

Only the first minute of each clip is analyzed. Short events may be missed. Local mode uses measured features, keyword matching and limited extraction of printed platform, gate, track and destination labels. Unlabeled rail destinations are marked as likely candidates. It cannot transcribe speech or identify arbitrary objects. OCR can join words, and valid source IDs alone cannot guarantee a model’s interpretation.
