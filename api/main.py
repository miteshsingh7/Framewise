import asyncio
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
from contextlib import asynccontextmanager
from mimetypes import guess_type
from pathlib import Path
from typing import Annotated

import redis
from fastapi import FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agent import ROOT, assistant, clearing
from media import WINDOW, analyze, metadata

db = MongoClient(
    os.getenv("MONGO_URL", "mongodb://mongo:27017"), serverSelectionTimeoutMS=5000
).framewise
cache = redis.from_url(
    os.getenv("REDIS_URL", "redis://redis"),
    decode_responses=True,
    socket_timeout=2,
    socket_connect_timeout=2,
)
local_header = Annotated[str, Header(alias="X-Framewise", pattern="^local$")]
limit = 40 * 1024 * 1024
types = {
    ext: kind
    for kind, extensions in {
        "image": "png jpg jpeg webp",
        "video": "mp4 webm",
        "audio": "mp3 wav flac ogg m4a",
    }.items()
    for ext in extensions.split()
}
ingest_lock = threading.Lock()
web_port = os.getenv("WEB_PORT", "3000")
origins = [f"http://{host}:{web_port}" for host in ("localhost", "127.0.0.1")]


def initialize():
    db.files.create_index("id", unique=True)
    # Upgrade existing workspaces without repeating OCR.
    for f in db.files.find({"size": {"$exists": False}}):
        folder = ROOT / f["id"]
        if (folder / "original").is_file():
            try:
                meta, _ = metadata(folder, f["kind"])
                if f["kind"] == "video" and meta["duration"]:
                    meta["until"] = min(
                        f.get("until", WINDOW), meta["duration"], WINDOW
                    )
                db.files.update_one({"_id": f["_id"]}, {"$set": meta})
            except (OSError, ValueError, subprocess.SubprocessError):
                continue


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(initialize)
    yield


app = FastAPI(title="Framewise", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Framewise"],
)


@app.exception_handler(redis.RedisError)
async def unavailable_cache(request: Request, error):
    return JSONResponse(
        status_code=503,
        content={"detail": "Approvals unavailable. Check Redis and try again."},
    )


@app.exception_handler(PyMongoError)
async def unavailable_store(request: Request, error):
    return JSONResponse(
        status_code=503,
        content={"detail": "Workspace storage unavailable. Check MongoDB."},
    )


@app.get("/health")
def health():
    db.command("ping")
    cache.ping()
    return {"ok": True}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def public(doc):
    return {
        key: doc.get(key)
        for key in ("id", "name", "kind", "size", "duration", "waveform")
    }


@app.get("/state")
def state():
    return dict(
        files=[public(f) for f in db.files.find({}, {"rows": 0}).sort("_id", 1)],
        history=list(db.turns.find({}, {"_id": 0}).sort("_id", -1).limit(80))[::-1],
        cloud=bool(os.getenv("OPENAI_API_KEY")),
    )


def ingest(name, data):
    name = Path(name.replace("\\", "/")).name
    kind = types.get(Path(name).suffix.lower().strip("."))
    if not kind or not data or len(data) > limit or len(name) > 255:
        raise HTTPException(
            422, f"Check file type, name or size (40 MiB maximum): {name[:100]}"
        )
    fid = digest(kind.encode() + data)
    folder = ROOT / fid
    # One API process per local workspace. Serialize imports, never reads.
    with ingest_lock:
        existing = db.files.find_one({"id": fid})
        if existing and (folder / "original").is_file():
            return public(existing)
        # Recover an interrupted import. Only touch our own hash-derived directory.
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        try:
            (folder / "original").write_bytes(data)
            doc = dict(id=fid, name=name, kind=kind, **analyze(folder, kind))
        except Exception as e:
            shutil.rmtree(folder, ignore_errors=True)
            raise HTTPException(
                422, f"Could not decode {name[:100]}. Check the format and size."
            ) from e
        db.files.replace_one({"id": fid}, doc, upsert=True)
        return public(doc)


@app.post("/upload")
def upload(files: list[UploadFile], local: local_header):
    if len(files) > 8:
        raise HTTPException(422, "Select up to eight files.")
    accepted, errors = [], []
    for f in files:
        try:
            accepted.append(ingest(f.filename or "", f.file.read(limit + 1)))
        except HTTPException as e:
            errors.append(e.detail)
    if errors:
        raise HTTPException(
            422, f"Imported {len(accepted)} of {len(files)}. " + " ".join(errors)
        )
    return accepted


@app.post("/examples")
def examples(local: local_header):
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
    path = ROOT / fid / ("001.jpg" if thumb else "original")
    if not path.is_file():
        raise HTTPException(404, "Source missing. Reimport the original file.")
    return FileResponse(
        path,
        media_type="image/jpeg"
        if thumb
        else guess_type(f["name"])[0] or "application/octet-stream",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


class Query(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)
    ]
    ids: list[str] = Field(max_length=8)
    cloud: bool = False
    token: str | None = Field(default=None, max_length=128)


def context_for(q):
    # Never share the history of deselected media with the external model.
    history = (
        db.turns.find({"refs.0": {"$exists": True}}, {"_id": 0})
        .sort("_id", -1)
        .limit(12)
    )
    selected = set(q.ids)
    relevant = [
        h
        for h in history
        if all(r["id"] in selected for r in h["refs"])
        and (not q.cloud or ("sources" in h and set(h["sources"]) <= selected))
    ]
    return relevant[:3][::-1] if q.cloud else relevant[:1]


def run_agent(q, files, context, approved):
    try:
        return assistant.invoke(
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


@app.post("/ask")
def ask(q: Query, local: local_header):
    start = time.perf_counter()
    files = list(db.files.find({"id": {"$in": q.ids}}, {"_id": 0}).sort("_id", 1))
    if len(files) != len(q.ids):
        raise HTTPException(422, "Check selected files.")
    clear = clearing(q.question)
    if clear:
        q.cloud = False
    if q.cloud and not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(409, "Set OPENAI_API_KEY to enable cloud analysis.")
    sensitive = clear or q.cloud
    context = [] if clear else context_for(q)
    revision = (
        db.turns.find_one({}, {"_id": 1}, sort=[("_id", -1)]) if sensitive else None
    )
    key = (
        db.name
        + ":v7:"
        + digest(
            json.dumps(
                [q.question, q.ids, q.cloud, context, str(revision)], sort_keys=True
            ).encode()
        )
    )
    if q.token and (not sensitive or cache.getdel("confirm:" + q.token) != key):
        raise HTTPException(409, "Approval expired or inputs changed. Ask again.")
    try:
        cached = None if sensitive else cache.get(key)
    except redis.RedisError:
        cached = None
    if cached:
        result = json.loads(cached)
    else:
        result = run_agent(q, files, context, bool(q.token))
        if result["status"] == "approval":
            token = secrets.token_urlsafe(32)
            cache.setex("confirm:" + token, 120, key)
            return dict(**result, token=token, action="clear" if clear else "cloud")
        if result["status"] == "cleared":
            if revision:
                db.turns.delete_many({"_id": {"$lte": revision["_id"]}})
            return result
        if not sensitive:
            try:
                cache.setex(key, 1800, json.dumps(result))
            except redis.RedisError:
                pass
    turn = dict(**result, question=q.question, cloud=q.cloud, sources=q.ids)
    db.turns.insert_one(turn.copy())
    return dict(
        **turn, cached=bool(cached), ms=round(1000 * (time.perf_counter() - start), 1)
    )
