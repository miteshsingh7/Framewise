import hashlib
import json
import os
import secrets
import shutil
import time
from mimetypes import guess_type
from pathlib import Path
from typing import Annotated

import redis
from fastapi import FastAPI, HTTPException, UploadFile, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from pymongo import MongoClient

from agent import ROOT, assistant, clearing
from media import analyze

app = FastAPI(title="Framewise")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Framewise"],
)
db = MongoClient(
    os.getenv("MONGO_URL", "mongodb://mongo:27017"), serverSelectionTimeoutMS=5000
).framewise
cache = redis.from_url(
    os.getenv("REDIS_URL", "redis://redis"), decode_responses=True, socket_timeout=2
)
secret_header = Annotated[str, Header(alias="X-Framewise", pattern="^local$")]
limit = 40 * 1024 * 1024
types = {
    "png": "image",
    "jpg": "image",
    "jpeg": "image",
    "webp": "image",
    "mp4": "video",
    "webm": "video",
    "mp3": "audio",
    "wav": "audio",
    "flac": "audio",
    "ogg": "audio",
    "m4a": "audio",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def public(doc):
    return {k: doc[k] for k in ["id", "name", "kind"]}


@app.get("/state")
def state():
    return dict(
        files=[public(f) for f in db.files.find().sort("_id", 1)],
        history=list(db.turns.find({}, {"_id": 0}).sort("_id", -1).limit(80))[::-1],
        cloud=bool(os.getenv("OPENAI_API_KEY")),
    )


def ingest(name, data):
    kind = types.get(Path(name).suffix.lower().strip("."))
    if not kind or not data or len(data) > limit:
        raise HTTPException(422, "Unsupported or empty file. Limit 40 MiB per file.")
    fid = digest(kind.encode() + data)
    existing = db.files.find_one({"id": fid})
    if existing:
        return public(existing)
    folder = ROOT / fid
    try:
        folder.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise HTTPException(409, "This file is already being indexed.")
    try:
        (folder / "original").write_bytes(data)
        doc = dict(
            id=fid, name=Path(name).name[:180], kind=kind, rows=analyze(folder, kind)
        )
        if kind == "video":
            doc["until"] = 2 * len(list(folder.glob("*.jpg")))
        db.files.insert_one(doc)
        return public(doc)
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(422, "Could not index " + name[:100]) from e


@app.post("/upload")
def upload(files: list[UploadFile], local: secret_header):
    if len(files) > 8:
        raise HTTPException(422, "Select up to eight files.")
    return [ingest(f.filename or "", f.file.read(limit + 1)) for f in files]


@app.post("/examples")
def examples(local: secret_header):
    return [
        ingest(p.name, p.read_bytes())
        for p in sorted(Path("/samples").glob("*"))
        if p.suffix in [".wav", ".mp4", ".png"]
    ]


@app.get("/media/{fid}")
def media(fid: str, thumb: bool = False):
    f = db.files.find_one({"id": fid})
    if not f or (thumb and f["kind"] == "audio"):
        raise HTTPException(404)
    return FileResponse(
        ROOT / fid / ("001.jpg" if thumb else "original"),
        media_type="image/jpeg"
        if thumb
        else guess_type(f["name"])[0] or "application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


class Query(BaseModel):
    question: str = Field(min_length=1, max_length=1200)
    ids: list[str] = Field(max_length=8)
    cloud: bool = False
    token: str | None = None


@app.post("/ask")
def ask(q: Query, local: secret_header):
    start = time.perf_counter()
    files = list(db.files.find({"id": {"$in": q.ids}}, {"_id": 0}).sort("_id", 1))
    if len(files) != len(q.ids):
        raise HTTPException(422, "Check selected files.")
    history = list(db.turns.find({}, {"_id": 0}).sort("_id", -1).limit(3))[::-1]
    clear = clearing(q.question)
    if clear:
        q.cloud = False
    if q.cloud and not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(409, "Set OPENAI_API_KEY to enable cloud analysis.")
    context = history if q.cloud else [h for h in history if h["refs"]][-1:]
    if clear:
        context = history
    key = digest(
        json.dumps([q.question, q.ids, q.cloud, context], sort_keys=True).encode()
    )
    approved = False
    if q.token:
        if not (q.cloud or clear) or cache.getdel("confirm:" + q.token) != key:
            raise HTTPException(409, "Approval expired or inputs changed. Ask again.")
        approved = True
    try:
        cached = None if q.cloud or clear else cache.get(db.name + ":v2:" + key)
    except redis.RedisError:
        cached = None
    if cached:
        result = json.loads(cached)
    else:
        try:
            result = assistant.invoke(
                dict(
                    question=q.question,
                    files=files,
                    history=context,
                    cloud=q.cloud,
                    approved=approved,
                )
            )["result"]
        except Exception as e:
            if q.cloud:
                raise HTTPException(
                    502, "Cloud analysis failed. Check API access and retry."
                ) from e
            raise
        if result["status"] == "approval":
            token = secrets.token_urlsafe(32)
            cache.setex("confirm:" + token, 120, key)
            return dict(**result, token=token)
        if result["status"] == "cleared":
            db.turns.delete_many({})
            return result
        if not q.cloud:
            try:
                cache.setex(db.name + ":v2:" + key, 1800, json.dumps(result))
            except redis.RedisError:
                pass
    turn = dict(**result, question=q.question, cloud=q.cloud)
    db.turns.insert_one(turn.copy())
    return dict(
        **turn, cached=bool(cached), ms=round(1000 * (time.perf_counter() - start), 1)
    )
