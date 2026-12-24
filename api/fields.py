"""Extract a small set of printed travel fields, with no fixed values or filenames."""

import re

NUMBER = re.compile(
    r"\b(platform|gate|track)\s*(?:no\.?|number|#|:)?\s*([A-Z]?\d+[A-Z]?)\b", re.I
)
# Accept explicitly labeled destinations. For rail boards with no label the
# text between the operator header and platform is only a candidate.
PLACE = r"([^\W\d_]+(?:[ .’'-]+[^\W\d_]+){0,5}?)"
END = r"(?=\s+(?:platform|gate|track|time|date|departure|arrival|via|from)\b|[|,;\n]|$)"
LABELED = re.compile(r"\bdestination\s*[:\-]?\s+" + PLACE + END, re.I)
BOARD = re.compile(r"\b\w*rail(?:way|ways)?\s+" + PLACE + r"\s+platform\s*\d", re.I)
COMPARISON = re.compile(r"\b(agree|match|same|different|compare|differ|disagree)\b")


def extract(text, field):
    """Return (value, inferred) only for a single unambiguous field."""
    if field == "destination":
        match = LABELED.search(text)
        if match:
            if len(re.findall(r"\bdestination\b", text, re.I)) != 1:
                return None
            return match[1], False
        match = BOARD.search(text)
        if (
            match
            and len(NUMBER.findall(text)) == 1
            and not re.search(
                r"\b(from|via|to|delayed|cancelled|arrival|platform)\b", match[1], re.I
            )
        ):
            return match[1], True
        return None
    values = {
        value.upper() for label, value in NUMBER.findall(text) if label.lower() == field
    }
    return (values.pop(), False) if len(values) == 1 else None


def requested_field(terms):
    """Leave literal searches (e.g. 'platform 9') to normal OCR matching."""
    plurals = {"platforms", "gates", "tracks", "destinations"}
    normalized = {term[:-1] if term in plurals else term for term in terms}
    labels = normalized & {"platform", "gate", "track", "destination"}
    modifiers = {
        "frame",
        "frames",
        "agree",
        "match",
        "differ",
        "disagree",
        "both",
        "they",
        "train",
        "board",
        "listed",
        "indicated",
        "appear",
        "appears",
    }
    if len(labels) == 1 and not normalized - labels - modifiers:
        return next(iter(labels))
    return None
