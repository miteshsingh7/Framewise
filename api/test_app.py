import time
import uuid
from pathlib import Path
from statistics import median

import pytest
from fastapi.testclient import TestClient

import agent
import main


@pytest.fixture
def client(monkeypatch, tmp_path):
    name = "eval_" + uuid.uuid4().hex
    database = main.db.client[name]
    monkeypatch.setattr(main, "db", database)
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(agent, "ROOT", tmp_path)
    monkeypatch.setattr(
        main, "cache", main.redis.from_url("redis://redis/13", decode_responses=True)
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(main.app, headers={"X-Framewise": "local"}) as c:
        yield c
    database.client.drop_database(name)


def test_benchmark(client):
    start = time.perf_counter()
    paths = sorted(
        p for p in Path("/samples").iterdir() if p.suffix in {".wav", ".png", ".mp4"}
    )
    r = client.post(
        "/upload", files=[("files", (p.name, p.read_bytes())) for p in paths]
    )
    assert r.status_code == 200, r.text
    print(f"Indexing: {time.perf_counter() - start:.3f}s")
    files = {f["kind"]: f["id"] for f in r.json()}
    assert len(files) == 3
    assert len(client.post("/examples").json()) == 3
    assert len(client.get("/state").json()["files"]) == 3

    def query(q):
        return (
            client.post("/ask", json={"ids": list(files.values()), "question": q})
            .raise_for_status()
            .json()
        )

    cases = [
        ("What does the image say?", ["Brighton", "Platform 4"], [("image", None)]),
        ("What is its dominant color?", ["blue"], [("image", None)]),
        (
            "What changes in the video?",
            ["Platform 4", "Platform 7"],
            [("video", 0), ("video", 4)],
        ),
        ("What color is it at the end?", ["red"], [("video", 4)]),
        ("When is the audio loudest?", ["2s"], [("audio", 2)]),
        (
            "Which files mention Brighton?",
            ["Brighton"],
            [("video", 0), ("video", 4), ("image", None)],
        ),
        ("Who is the photographer?", ["verify"], []),
        ("Which one?", ["Which source"], []),
    ]
    times = []
    for q, expect, refs in cases:
        start = time.perf_counter()
        answer = query(q)
        assert not answer["cached"]
        times.append(1000 * (time.perf_counter() - start))
        print(q, answer["answer"], round(times[-1], 1))
        assert all(w in answer["answer"] for w in expect), answer
        assert {(r["id"], r["t"]) for r in answer["refs"]} == {
            (files[k], t) for k, t in refs
        }
    assert len(client.get("/state").json()["history"]) == 8
    assert query("Which one?")["cached"]
    print(f"Median {median(times):.1f} ms, max {max(times):.1f} ms")
    assert (
        client.get(
            "/media/" + files["video"], headers={"Range": "bytes=0-99"}
        ).status_code
        == 206
    )


def test_consent(client, monkeypatch):
    files = client.post("/examples").json()
    body = dict(question="Describe this.", ids=[files[0]["id"]], cloud=True)
    assert client.post("/ask", json=body).status_code == 409
    monkeypatch.setenv("OPENAI_API_KEY", "fake")

    def blocked(*args, **kwargs):
        raise RuntimeError("network disabled")

    import openai

    monkeypatch.setattr(openai, "OpenAI", blocked)
    response = client.post("/ask", json=body).json()
    assert response["status"] == "approval"
    body["token"] = response["token"]
    assert client.post("/ask", json=dict(body, question="Changed")).status_code == 409
    assert client.post("/ask", json=body).status_code == 409
    body.pop("token")
    body["token"] = client.post("/ask", json=body).json()["token"]
    assert client.post("/ask", json=body).status_code == 502
    assert client.post("/ask", json=body).status_code == 409


def test_guardrails(client):
    assert (
        client.post("/upload", files={"files": ("fake.png", b"junk")}).status_code
        == 422
    )
    assert (
        client.post("/ask", json={"question": "What?", "ids": []}).json()["status"]
        == "clarify"
    )
    assert (
        client.post("/ask", json={"question": "What?", "ids": ["bad"]}).status_code
        == 422
    )
    assert client.get("/media/bad").status_code == 404


def test_clear(client):
    body = dict(question="What?", ids=[])
    client.post("/ask", json=body)
    body["question"] = "Clear chat"
    a = client.post("/ask", json=body).json()
    assert a["status"] == "approval"
    assert len(client.get("/state").json()["history"]) == 1
    body["token"] = a["token"]
    assert client.post("/ask", json=body).json()["status"] == "cleared"
    assert not client.get("/state").json()["history"]
    assert client.post("/ask", json=body).status_code == 409


def test_cloud_evidence(client, monkeypatch):
    """Exercise SDK serialization and structured output with an in-memory transport."""
    import json

    import httpx
    import openai

    calls = []
    indices = [1, 2]

    def respond(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/transcriptions"):
            assert b"clip.wav" in request.content
            return httpx.Response(
                200,
                json=dict(
                    language="en",
                    duration=8,
                    text="Example",
                    segments=[
                        dict(
                            id=0,
                            start=2.0,
                            end=3.0,
                            text="Example",
                            seek=0,
                            tokens=[],
                            temperature=0,
                            avg_logprob=0,
                            compression_ratio=1,
                            no_speech_prob=0,
                        )
                    ],
                ),
            )
        assert b"data:image/jpeg;base64" in request.content
        assert b"Example" in request.content
        content = json.dumps(dict(answer="Test response", evidence=indices))
        return httpx.Response(
            200,
            json=dict(
                id="test",
                created=1,
                model="gpt-4o-mini",
                object="chat.completion",
                choices=[
                    dict(
                        index=0,
                        finish_reason="stop",
                        message=dict(role="assistant", content=content),
                    )
                ],
            ),
        )

    openai_client = openai.OpenAI

    def mocked_client(**kwargs):
        return openai_client(
            api_key="mock",
            http_client=httpx.Client(transport=httpx.MockTransport(respond)),
        )

    monkeypatch.setattr(openai, "OpenAI", mocked_client)
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    ids = [f["id"] for f in client.post("/examples").json() if f["kind"] != "video"]
    body = dict(question="Compare these.", ids=ids, cloud=True)

    def approved():
        prompt = client.post("/ask", json=body).json()
        return (
            client.post("/ask", json=dict(body, token=prompt["token"]))
            .raise_for_status()
            .json()
        )

    result = approved()
    assert len(calls) == 2
    assert {r["t"] for r in result["refs"]} == {2, None}
    indices.append(99)
    assert approved()["status"] == "unknown"


def test_conversation(client):
    files = client.post("/examples").json()
    ids = {f["kind"]: f["id"] for f in files}
    assert next(f for f in files if f["kind"] == "video")["duration"] == 8
    assert len(next(f for f in files if f["kind"] == "audio")["waveform"]) == 128

    def ask(q):
        return (
            client.post("/ask", json={"ids": list(ids.values()), "question": q})
            .raise_for_status()
            .json()
        )

    assert "red" in ask("What color is the video at the end?")["answer"]
    assert "green" in ask("And at the beginning?")["answer"]
    assert "Platform 7" in ask("What happens at 00:04?")["answer"]
    assert "8 seconds" in ask("How long is the video?")["answer"]
    assert "8 seconds" in ask("What about the audio?")["answer"]
    assert [r["id"] for r in ask("What does the ticket say?")["refs"]] == [ids["image"]]
    for q in (
        "Which files say London?",
        "What color is the car in the image?",
        "Which files show platform 9?",
        "What is visible at 00:08?",
    ):
        result = ask(q)
        assert result["status"] == "unknown" and not result["refs"], result
    result = ask("Which files show platform 7?")
    assert [(r["id"], r["t"]) for r in result["refs"]] == [(ids["video"], 4)]


def test_mixed_batch(client):
    files = [
        ("files", ("bad.jpg", b"junk")),
        ("files", ("good.wav", Path("/samples/Platform.wav").read_bytes())),
    ]
    res = client.post("/upload", files=files)
    assert res.status_code == 422 and "Imported 1 of 2" in res.json()["detail"]
    assert len(client.get("/state").json()["files"]) == 1
    assert client.post("/ask", json={"ids": [], "question": "   "}).status_code == 422


def test_approval_revision(client):
    body = {"question": "Clear chat", "ids": []}
    token = client.post("/ask", json=body).json()["token"]
    client.post("/ask", json={"question": "Hello", "ids": []})
    assert client.post("/ask", json=dict(body, token=token)).status_code == 409
    assert len(client.get("/state").json()["history"]) == 1


def test_cloud_frame_selection():
    frames = [dict(t=i * 2) for i in range(30)]
    assert dict(t=32) in agent.choose_frames(frames, "What changes at 00:33?")
    assert len(agent.choose_frames(frames, "Compare")) == 6


def test_context_scopes(client):
    main.db.turns.insert_many(
        [
            {"question": "older", "refs": [{"id": "public"}], "sources": ["public"]},
            {
                "question": "private conversation",
                "refs": [{"id": "public"}],
                "sources": ["public", "private"],
            },
            {
                "question": "another source",
                "refs": [{"id": "private"}],
                "sources": ["private"],
            },
        ]
    )
    q = main.Query(question="Follow up", ids=["public"], cloud=True)
    assert [h["question"] for h in main.context_for(q)] == ["older"]


def test_unavailable_redis(client, monkeypatch):
    def offline(*args):
        raise main.redis.ConnectionError("test")

    monkeypatch.setattr(main.cache, "get", offline)
    monkeypatch.setattr(main.cache, "setex", offline)
    assert client.post("/ask", json={"ids": [], "question": "What?"}).status_code == 200
    assert (
        client.post("/ask", json={"ids": [], "question": "Clear chat"}).status_code
        == 503
    )
    assert len(client.get("/state").json()["history"]) == 1


def test_missing_media_reimport(client):
    data = Path("/samples/Platform.wav").read_bytes()

    def add():
        return client.post("/upload", files={"files": ("example.wav", data)}).json()[0]

    fid = add()["id"]
    path = main.ROOT / fid / "original"
    path.unlink()
    assert client.get("/media/" + fid).status_code == 404
    assert add()["id"] == fid
    assert path.read_bytes() == data
    assert len(client.get("/state").json()["files"]) == 1


def test_no_approval_for_cloud_without_input(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    result = client.post(
        "/ask", json={"ids": [], "question": "What?", "cloud": True}
    ).json()
    assert result["status"] == "clarify" and "token" not in result


def test_upgrade_missing_video_metadata(client):
    # Workspaces created before the duration field have neither size nor until.
    data = Path("/samples/Departures.mp4").read_bytes()
    folder = main.ROOT / "legacy"
    folder.mkdir()
    (folder / "original").write_bytes(data)
    main.db.files.insert_one(
        {"id": "legacy", "name": "old.mp4", "kind": "video", "rows": []}
    )
    main.initialize()
    main.initialize()
    upgraded = main.db.files.find_one({"id": "legacy"})
    assert upgraded["until"] == upgraded["duration"] == 8
    assert upgraded["size"] == len(data)
    assert (folder / "original").read_bytes() == data
