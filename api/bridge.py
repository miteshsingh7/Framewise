"""Run with docker compose exec -T api python bridge.py."""

import httpx
from mcp.server.mcpserver import MCPServer

server = MCPServer("Framewise")
client = httpx.Client(
    base_url="http://127.0.0.1:8000", headers={"X-Framewise": "local"}
)


@server.tool()
def list_media() -> list[dict]:
    """List local indexed sources and their IDs."""
    return [
        {key: f[key] for key in ("id", "name", "kind", "duration")}
        for f in client.get("/state").raise_for_status().json()["files"]
    ]


@server.tool()
def ask_media(question: str, ids: list[str]) -> dict:
    """Ask locally about selected sources. Adds a turn to the shared history. No cloud access."""
    return (
        client.post("/ask", json=dict(question=question, ids=ids))
        .raise_for_status()
        .json()
    )


if __name__ == "__main__":
    server.run()
