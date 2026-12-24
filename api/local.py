"""Deterministic evidence tools for the no-key path.

Separate the subject (files, time) from the operation so that a follow-up can
replace one without accidentally reusing a previous timestamp or search term.
"""

import re
from pathlib import Path

from fields import COMPARISON, extract, requested_field
from media import STEP, WINDOW

KINDS = {
    "video": r"videos?|clips?|footage|mp4|webm",
    "image": r"images?|photos?|pictures?|png|jpg|jpeg|webp",
    "audio": r"audio|wav|mp3|recordings?|soundtrack",
}
CLOCK = re.compile(r"\b(?:(\d+):([0-5]\d)|(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?))\b")
COLORS = set("red orange yellow green teal blue purple pink white gray black".split())
FOLLOW = re.compile(
    r"\b(it|its|that|then|there|after|later|earlier|end|before|same|beginning|start|instead)\b|^(and|what about|how about)\b"
)
# These words describe the request, not the text to look for.
FILLER = set(
    """a an is are were was do does can could would you please me i in on at of the with to from
for and or by there this these those my its it that what which where when how any all both across each other
files file sources source media visible written printed displayed read reads say says saying words word
text texts mention mentions show shows showing shown contain contains appear appears see seen find search look
locate tell list give time timestamp timestamps did during as have has get out near first last final beginning
end start later earlier after before then about instead compare comparison different difference differences
changes change changed between summarize summarise describe happens happen happened here on-screen
screen number numbers same also only dominates predominant dominant main background colours colors color colour """.split()
)


def timestamp(text):
    match = CLOCK.search(text)
    if match:
        return float(match[3] or 0) + 60 * int(match[1] or 0) + int(match[2] or 0)
    return None


def ref(f, r):
    return dict(id=f["id"], name=f["name"], t=None if f["kind"] == "image" else r["t"])


def normalize(text):
    # OCR sometimes joins a label and its number. Preserve the stored text.
    return re.sub(r"([a-zA-Z])([0-9])", r"\1 \2", text)


def scope(files, q, previous):
    named = []
    # Prefer a full filename. Only treat a bare stem as an alias when it
    # identifies one source and does not conflict with an explicit medium.
    explicit = {
        kind
        for kind, pattern in KINDS.items()
        if re.search(r"\b(?:" + pattern + r")\b", q)
    }
    stems = [Path(f["name"]).stem.lower() for f in files]
    for f in files:
        name = f["name"].lower()
        stem = Path(name).stem
        if name in q:
            named.append(f)
            q = q.replace(name, " ")
        elif (
            len(stem) > 2
            and stems.count(stem) == 1
            and (not explicit or f["kind"] in explicit or COMPARISON.search(q))
            and stem not in {"platform", "gate", "track", "destination"}
            and stem not in FILLER
            and re.search(r"\b" + re.escape(stem) + r"\b", q)
        ):
            # An OCR search like "platform 7" is not a reference to Platform.wav.
            if re.search(
                r"\b(?:the|in|from|on|about) " + re.escape(stem) + r"\b(?!\s*\d)", q
            ) and not re.search(r"\b(?:which|when|where)\b", q):
                named.append(f)
                q = re.sub(r"\b" + re.escape(stem) + r"\b", " ", q)
    kinds = []
    for kind, pattern in KINDS.items():
        q, count = re.subn(r"\b(?:" + pattern + r")\b", " ", q)
        if count:
            kinds.append(kind)
    if (
        "audio" in kinds
        and "video" not in kinds
        and re.search(r"\b(loud|loudest|peak|sound|volume|louder)\b", q)
        and not named
    ):
        # A video may contain the only soundtrack in the selection.
        if not any(f["kind"] == "audio" for f in files):
            kinds.append("video")
    # A ticket can be an image even when the filename is unrelated.
    if re.search(r"\bticket\b", q) and COMPARISON.search(q) and "video" in kinds:
        kinds.append("image")
        q = re.sub(r"\bticket\b", " ", q)
    if kinds or named:
        if COMPARISON.search(q) and not set(kinds).issubset({f["kind"] for f in files}):
            return [], q
        files = [f for f in files if f["kind"] in kinds or f in named]
    elif (
        previous
        and FOLLOW.search(q)
        and not re.search(r"\b(all|both|across|files|sources)\b", q)
    ):
        prior = {r["id"] for r in previous["refs"]}
        if prior.intersection(f["id"] for f in files):
            files = [f for f in files if f["id"] in prior]
    return files, q


def classify(q, previous):
    if re.search(r"\b(duration|how long|length)\b", q):
        return "duration"
    if re.search(
        r"\b(loud|loudest|louder|peak|volume|decibels?|sound level|dbfs)\b", q
    ):
        return "peak"
    if re.search(r"\b(colou?rs?|background|dominates)\b", q):
        return "color"
    if re.search(r"\b(changes?|changed|differences?|different|compare)\b", q):
        return "compare"
    if re.search(
        r"\b(text|words?|read|says?|written|sign|display|summari[sz]e|describe|happens?|happened|show[s]?)\b",
        q,
    ):
        return "read"
    if previous and (FOLLOW.search(q) or timestamp(q) is not None) and not terms_for(q):
        return previous.get("intent", "read")
    return "read"


def terms_for(q):
    quoted = re.findall(r'["“]([^"”]+)["”]', q)
    if quoted:
        return set(re.findall(r"\w+", " ".join(quoted)))
    cleaned = re.sub(r"['’]s\b", "", CLOCK.sub("", q))
    return set(re.findall(r"\w+", cleaned)) - FILLER


OCCURRENCE = re.compile(
    r"\b(?P<before>first|last)\b(?=.*\b(?:appear|appears|appeared|seen|shown|displayed|occurrence)\b)"
    r"|\b(?:appear|appears|appeared|seen|shown|displayed)\s+(?P<after>first|last)\b"
    r"|\b(?P<time>first|last)\s+time\b"
)
DURATION_TERMS = {
    "duration",
    "length",
    "long",
    "total",
    "full",
    "entire",
    "runtime",
    "run",
    "seconds",
    "minutes",
}
PEAK_TERMS = {
    "loud",
    "loudest",
    "louder",
    "highest",
    "peak",
    "volume",
    "level",
    "levels",
    "sound",
    "sounds",
    "noise",
    "decibel",
    "decibels",
    "dbfs",
    "power",
    "energy",
    "overall",
    "max",
    "maximum",
    "window",
    "moment",
    "moments",
    "part",
    "section",
    "point",
    "clip",
    "recording",
    "track",
    "soundtrack",
}


def occurrence_direction(match):
    return next((group for group in match.groups() if group), None)


def moments(f, q):
    rows = [r for r in f["rows"] if "frame" in r]
    second = timestamp(q)
    if second is not None:
        # A range requires its own comparison, not a single timestamp.
        if len(CLOCK.findall(q)) != 1:
            return []
        if f["kind"] != "video":
            return []
        end = f.get("until", WINDOW)
        if second > end or (second == end and not re.search(r"\bbefore\b", q)):
            return []
        if re.search(r"\bbefore\b", q):
            return [r for r in rows if r["t"] < second][-1:]
        if re.search(r"\bafter\b", q):
            # Walk by sampling step so deduplicated static frames stay observable.
            next_t = (int(second // STEP) + 1) * STEP
            if next_t >= end:
                return []
            candidates = [r for r in rows if r["t"] <= next_t]
            return [{**candidates[-1], "t": next_t}] if candidates else []
        return [r for r in rows if r["t"] <= second][-1:]
    if OCCURRENCE.search(q):
        # Match the content before choosing its first or last appearance.
        return rows if f["kind"] == "video" else []
    if re.search(r"\b(last|end|later|finally|final|after)\b", q):
        if (f.get("duration") or 0) > WINDOW:
            return []
        return rows[-1:]
    if re.search(r"\b(first|start|beginning|earlier|before)\b", q):
        return rows[:1]
    return rows


def measurements(files, intent, q):
    if intent == "duration":
        # Container metadata cannot measure an event within a recording.
        if terms_for(q) - DURATION_TERMS:
            return []
        return [
            (f, {"t": 0}, f"File duration: {f['duration']:g} seconds.")
            for f in files
            if f.get("duration")
        ]
    # Whole-track audio power cannot isolate a named sound event.
    if terms_for(q) - PEAK_TERMS:
        return []
    rows = [(f, r) for f in files for r in f["rows"] if "db" in r]
    if rows and re.search(r"loudest|highest|louder", q):
        top = max(r["db"] for _, r in rows)
        rows = [(f, r) for f, r in rows if r["db"] == top]
    results = []
    for f, r in rows:
        if r["db"] <= -99:
            detail = "The analyzed audio is silent."
        else:
            detail = f"The loudest window starts at {r['t']:g}s ({r['db']} dBFS)."
        results.append((f, r, detail + f" Analyzed {r['duration']:g}s of audio."))
    return results


def visual_matches(files, intent, q):
    occurrence = OCCURRENCE.search(q)
    terms = terms_for(q)
    if occurrence:
        terms -= {"appeared", "occurrence"}
    hue = terms & COLORS
    if "color" == intent and terms - hue:
        # A whole-frame statistic cannot establish an object's color.
        return []
    if intent == "color" or (hue and not (terms - hue)):
        intent = "color"
        terms -= hue
    if (
        intent == "read"
        and not terms
        and not re.search(
            r"\b(says?|texts?|read|words?|written|display|describe|happens?|show[s]?|summari[sz]e)\b",
            q,
        )
        and timestamp(q) is None
        and not FOLLOW.search(q)
    ):
        return []
    results = []
    for f in files:
        rows = moments(f, q)
        if occurrence and occurrence_direction(occurrence) == "last":
            rows = rows[::-1]
        for r in rows:
            text = normalize(r["text"])
            words = set(re.findall(r"\w+", text.lower()))
            if not terms.issubset(words):
                continue
            if intent == "color":
                if hue and r["color"] not in hue:
                    continue
                detail = f"The dominant color is {r['color']}."
            elif text:
                detail = f"“{text}”"
            elif intent == "compare" or re.search("describe|show|happen", q):
                detail = f"The dominant color is {r['color']}."
            else:
                continue
            results.append((f, r, detail))
            if occurrence:
                break
    return results


def field_answer(files, query, field):
    """Quote the source next to each value. Compare only complete evidence."""
    compare = bool(COMPARISON.search(query))
    sources = [f for f in files if f["kind"] != "audio"]
    evidence = []
    for f in sources:
        # A time qualifier in a comparison applies to the moving source.
        rows = moments(f, "" if compare and f["kind"] == "image" else query)
        if compare and not rows:
            return {"route": "unknown"}
        for row in rows:
            text = normalize(row["text"])
            found = extract(text, field)
            if found:
                value, inferred = found
                label = f["name"] + (
                    f" · {row['t']:g}s" if f["kind"] == "video" else ""
                )
                detail = f"{'Likely ' if inferred else ''}{field.title()} {value}"
                evidence.append(
                    (ref(f, row), value.casefold(), f"{label}  —  {detail}. “{text}”")
                )
            elif compare:
                return {"route": "unknown"}
    if not evidence or (compare and (len(evidence) < 2 or len(evidence) > 12)):
        return {"route": "unknown"}
    lines = [line for _, _, line in evidence[:12]]
    if compare:
        same = len({value for _, value, _ in evidence}) == 1
        lines.insert(0, f"The {field} values {'match' if same else 'differ'}.")
    if len(evidence) > 12:
        lines.append("Showing the first 12 matches.")
    return {
        "result": {
            "answer": "\n".join(lines),
            "refs": [r for r, _, _ in evidence[:12]],
            "status": "answer",
            "intent": "read",
        },
        "route": "done",
    }


def search(s):
    q = s["question"].strip().lower()
    previous = next((h for h in reversed(s["history"]) if h["refs"]), None)
    files, query = scope(s["files"], q, previous)
    if not files:
        return {"route": "unknown"}
    field = requested_field(terms_for(query))
    if (
        field
        and not OCCURRENCE.search(query)
        and not re.search(r'["“]|\b(colou?rs?|mention|contains?|changes?)\b', query)
    ):
        return field_answer(files, query, field)
    intent = classify(query, previous)
    if intent in ("duration", "peak") and timestamp(query) is not None:
        return {"route": "unknown"}
    if intent in ("duration", "peak"):
        matches = measurements(files, intent, query)
    else:
        matches = visual_matches(files, intent, query)
    if not matches:
        return {"route": "unknown"}
    lines, refs = [], []
    for f, r, detail in matches[:12]:
        label = f["name"]
        if f["kind"] == "video" and intent not in ("duration", "peak"):
            label += f" · {r['t']:g}s"
        lines.append(f"{label}  —  {detail}")
        refs.append(ref(f, r))
    if intent == "compare" and len(matches) == 2 and refs[0]["id"] == refs[1]["id"]:
        before, after = (normalize(r["text"]).split() for _, r, _ in matches)
        # Compare numeric labels even if OCR merged two words elsewhere.
        if "".join(before) != "".join(after) and len(before) != len(after):
            before, after = (
                [v for v in words if v.isdigit()] for words in (before, after)
            )
        # Only summarize a single substitution when the surrounding text agrees.
        if len(before) == len(after):
            changes = [(a, b) for a, b in zip(before, after, strict=True) if a != b]
            if len(changes) == 1:
                a, b = changes[0]
                lines.insert(
                    0, f"At {refs[1]['t']}s, the display changes from “{a}” to “{b}”."
                )
    if len(matches) > 12:
        lines.append("Showing the first 12 matches.")
    return {
        "result": dict(
            answer="\n".join(lines), refs=refs, status="answer", intent=intent
        ),
        "route": "done",
    }
