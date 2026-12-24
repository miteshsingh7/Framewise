"""Exercise the app from a separate stdio client using only Python's stdlib.
Load the sample files first. This adds one question to the local history.
"""

import json
import subprocess


def main():
    with subprocess.Popen(
        ["docker", "compose", "exec", "-T", "api", "python", "bridge.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:

        def rpc(method, params, seq=None):
            msg = {"jsonrpc": "2.0", "method": method, "params": params}
            if seq:
                msg["id"] = seq
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()
            if seq:
                for line in proc.stdout:
                    response = json.loads(line)
                    if response.get("id") == seq:
                        if "error" in response:
                            raise RuntimeError(response["error"])
                        return response["result"]
                raise RuntimeError("MCP process ended without responding")

        rpc(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "clientInfo": {"name": "smoke", "version": "1"},
                "capabilities": {},
            },
            1,
        )
        rpc("notifications/initialized", {})
        tools = rpc("tools/list", {}, 2)["tools"]
        assert {"ask_media", "list_media"} <= {tool["name"] for tool in tools}
        result = rpc("tools/call", {"name": "list_media", "arguments": {}}, 3)
        assert not result.get("isError")
        files = result["structuredContent"]["result"]
        ticket = next((f for f in files if f["name"] == "Ticket.png"), None)
        assert ticket, "Load sample files in Framewise first."
        response = rpc(
            "tools/call",
            {
                "name": "ask_media",
                "arguments": {
                    "ids": [ticket["id"]],
                    "question": "What does the image say?",
                },
            },
            4,
        )
        assert not response.get("isError")
        answer = response.get("structuredContent") or json.loads(
            response["content"][0]["text"]
        )
        assert (
            "Brighton" in answer["answer"] and answer["refs"][0]["id"] == ticket["id"]
        )
        proc.stdin.close()
        assert proc.wait(timeout=15) == 0
        print("MCP discovery and cited answer passed.")


if __name__ == "__main__":
    main()
