"""Offline indexing. Keep decoders bounded and reject network inputs."""

import colorsys
import math
import re
import subprocess
import threading
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageOps
from rapidocr_onnxruntime import RapidOCR

ocr = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
lock = threading.Lock()
Image.MAX_IMAGE_PIXELS = 24_000_000
WINDOW = 60
STEP = 2
RATE = 16000
FORMATS = "mov,matroska,webm,wav,mp3,flac,ogg,aac"


def ffmpeg(path, *args, log="error", check=True):
    return subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-nostdin",
            "-hide_banner",
            "-v",
            log,
            "-protocol_whitelist",
            "file,pipe",
            "-format_whitelist",
            FORMATS,
            "-i",
            str(path),
            *args,
        ],
        capture_output=True,
        timeout=40,
        check=check,
    )


def decode(path, *args):
    return ffmpeg(path, *args).stdout


def duration(path):
    # The bundled FFmpeg executable reports container duration before decoding.
    info = ffmpeg(path, log="info", check=False).stderr
    match = re.search(rb"Duration: (\d+):(\d+):([\d.]+)", info)
    if match:
        return round(int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3]), 3)
    return None


def color(im):
    rgb = im.resize((80, 60)).quantize(8)
    i = max(rgb.getcolors())[1]
    h, s, v = colorsys.rgb_to_hsv(
        *(x / 255 for x in rgb.getpalette()[3 * i : 3 * i + 3])
    )
    if v < 0.14:
        return "black"
    if s < 0.16:
        return "white" if v > 0.88 else "gray"
    for limit, name in zip(
        [15, 42, 70, 161, 195, 255, 290, 345, 361],
        "red orange yellow green teal blue purple pink red".split(),
        strict=True,
    ):
        if h * 360 < limit:
            return name


def visuals(folder: Path, kind):
    path = folder / "original"
    if kind == "image":
        with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as source:
            if source.width * source.height > Image.MAX_IMAGE_PIXELS:
                raise ValueError("Image too large")
            im = ImageOps.exif_transpose(source).convert("RGB")
            im.thumbnail((1200, 1200))
            im.save(folder / "001.jpg", quality=92)
    else:
        decode(
            path,
            "-an",
            "-t",
            str(WINDOW),
            "-vf",
            f"fps=1/{STEP}:round=up:start_time=0,scale=960:540:force_original_aspect_ratio=decrease",
            "-frames:v",
            str(WINDOW // STEP),
            "-q:v",
            "2",
            str(folder / "%03d.jpg"),
        )
    frames = sorted(folder.glob("*.jpg"))
    if not frames:
        raise ValueError("No frames")
    last = None
    rows = []
    for index, frame in enumerate(frames):
        with Image.open(frame) as im:
            tiny = np.array(im.resize((64, 36)), dtype=float)
            if last is not None and np.mean(abs(tiny - last)) < 0.25:
                continue
            last = tiny
            with lock:
                result, _ = ocr(str(frame))
            words = " ".join(s for _, s, p in result or [] if p > 0.65)[:600]
            rows.append(
                dict(t=index * STEP, text=words, color=color(im), frame=frame.name)
            )
    return rows


def audio_info(path):
    raw = decode(
        path,
        "-vn",
        "-t",
        str(WINDOW),
        "-ac",
        "1",
        "-ar",
        str(RATE),
        "-f",
        "s16le",
        "pipe:1",
    )
    data = np.frombuffer(raw, dtype="<i2").astype(float) / 32768
    if not data.size:
        raise ValueError("Empty audio")
    energy = [
        float(np.mean(data[i : i + RATE // 2] ** 2))
        for i in range(0, len(data), RATE // 2)
    ]
    peak = int(np.argmax(energy))
    bars = np.array([np.max(abs(x)) for x in np.array_split(data, min(128, len(data)))])
    waveform = np.rint(100 * bars / max(float(bars.max()), 1e-6)).astype(int).tolist()
    row = dict(
        t=peak / 2,
        db=round(10 * math.log10(max(energy[peak], 1e-10)), 1),
        duration=round(len(data) / RATE, 3),
    )
    return row, waveform


def metadata(folder, kind):
    path = folder / "original"
    meta = {"size": path.stat().st_size, "duration": None, "waveform": []}
    if kind != "image":
        meta["duration"] = duration(path)
        if kind == "audio":
            sound, meta["waveform"] = audio_info(path)
            if meta["duration"] is None and sound["duration"] < WINDOW:
                meta["duration"] = sound["duration"]
            return meta, sound
        try:
            sound, _ = audio_info(path)
            return meta, sound
        except (ValueError, subprocess.CalledProcessError):
            # Video without an audio stream is still usable.
            pass
    return meta, None


def analyze(folder, kind):
    meta, sound = metadata(folder, kind)
    rows = [] if kind == "audio" else visuals(folder, kind)
    if sound:
        rows.append(sound)
    if kind == "video":
        meta["until"] = min(
            meta["duration"] or STEP * len(list(folder.glob("*.jpg"))), WINDOW
        )
    return dict(**meta, rows=rows)
