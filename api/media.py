"""Bounded local decoding. Store only derived evidence and normalized previews."""

import colorsys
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
Image.MAX_IMAGE_PIXELS = 24000000


def decode(path, *args):
    return subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-format_whitelist",
            "mov,matroska,webm,wav,mp3,flac,ogg,aac",
            "-i",
            str(path),
            *args,
        ],
        capture_output=True,
        timeout=40,
        check=True,
    ).stdout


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
    ):
        if h * 360 < limit:
            return name


def analyze(folder: Path, kind):
    path = folder / "original"
    rows = []
    if kind == "image":
        with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1200, 1200))
            im.save(folder / "001.jpg", quality=92)
    if kind == "video":
        decode(
            path,
            "-t",
            "60",
            "-vf",
            "fps=1/2:round=up:start_time=0,scale=960:540:force_original_aspect_ratio=decrease",
            "-frames:v",
            "30",
            "-q:v",
            "2",
            str(folder / "%03d.jpg"),
        )
    frames = sorted(folder.glob("*.jpg"))
    if kind != "audio" and not frames:
        raise ValueError("No frames")
    last = None
    for index, frame in enumerate(frames):
        with Image.open(frame) as im:
            tiny = np.array(im.resize((64, 36)), dtype=float)
            if last is not None and np.mean(abs(tiny - last)) < 0.25:
                continue
            last = tiny
            with lock:
                result, _ = ocr(str(frame))
            words = " ".join(s for _, s, p in result or [] if p > 0.65)[:600]
            words = re.sub(r"([a-zA-Z])([0-9])", r"\1 \2", words)
            rows.append(
                dict(t=index * 2, text=words, color=color(im), frame=frame.name)
            )
    if kind != "image":
        try:
            raw = decode(
                path,
                "-vn",
                "-t",
                "60",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "s16le",
                "pipe:1",
            )
        except subprocess.CalledProcessError:
            if kind == "video":
                return rows
            raise
        data = np.frombuffer(raw, dtype="<i2").astype(float) / 32768
        if not data.size:
            raise ValueError("Empty audio")
        energy = [
            float(np.mean(data[i : i + 8000] ** 2)) for i in range(0, len(data), 8000)
        ]
        peak = int(np.argmax(energy))
        rows.append(
            dict(
                t=peak / 2,
                db=round(10 * np.log10(max(energy[peak], 1e-10)), 1),
                duration=round(len(data) / 16000, 3),
            )
        )
    return rows
