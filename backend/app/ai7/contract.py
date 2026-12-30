"""The same request and evidence contract drives every topic."""

import hashlib
import math
import re
from collections import defaultdict
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID
    chat_id: UUID
    question: str = Field(min_length=1, max_length=4000)
    reference: UUID | None = None
    mode: Literal["research", "management", "operational"] = "research"
    source: Literal["web", "mixed", "radar", "documents", "documents_web"] = "web"
    versions: list[UUID] = Field(default_factory=list, max_length=5)
    public_query: str = Field(default="", max_length=450)
    action: Literal["ask", "simplify", "summarize", "translate", "plot"] = "ask"
    output: Literal["English", "Indonesian", "Malay", ""] = ""

    def fingerprint(self):
        # Bind the idempotency key to all normalized inputs, without storing a second copy.
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    @model_validator(mode="after")
    def valid(self):
        if bool(self.versions) != self.source.startswith("documents") or len(
            set(self.versions)
        ) != len(self.versions):
            raise ValueError("Select distinct document versions in document mode only")
        if self.action != "ask" and not self.reference:
            raise ValueError("Choose an original response")
        if self.action == "translate" and not self.output:
            raise ValueError("Choose a language")
        return self


QUOTED = re.compile(
    r"""(?s)\x60{1,3}.*?\x60{1,3}|"[^"]*"|“[^”]*”|‘[^’]*’|(?<!\w)'[^']*'|\S+\.(?:pdf|txt|docx)|https?://\S+""",
    re.I,
)


def language(question, previous="English"):
    q = QUOTED.sub(" ", question).lower()
    q = re.sub(
        r"\bbahasa (indonesia|malaysia)\b",
        lambda m: "indonesian" if m[1] == "indonesia" else "malay",
        q,
    )
    targets = re.findall(
        r"\b(?:in|into|to|dalam|ke|gunakan|use|using|pakai)\s+(?:the\s+)?(?:bahasa\s+)?(english|inggris|inggeris|indonesian|melayu|malay)\b",
        q,
    )
    if targets:
        return (
            "English"
            if targets[-1].startswith(("eng", "ing"))
            else "Malay"
            if targets[-1].startswith(("mal", "mel"))
            else "Indonesian"
        )
    words = re.findall(r"[a-z]+", q)
    if re.search(
        r"\b(what|where|which|when|why|how|explain|summari[sz]e|compare|can you|please|translate|tell me|write|now give|show me)\b",
        q,
    ):
        return "English"
    if re.search(
        r"\b(pilihan raya|apakah beza|beza|bagaimanakah|suruhanjaya|maklumat|boleh|kakitangan|adakah|ringkaskan)\b",
        q,
    ):
        return "Malay"
    en = sum(
        w
        in "this that the in and of is are did would draft which if for its it does to about who give me reports with brief show now".split()
        for w in words
    )
    ind = sum(
        w
        in "bagaimana apa siapa situasi dibandingkan tetangga mengulas terkait jelaskan mengapa kenapa bandingkan apakah buat tolong buatkan berikan ringkas perbedaan ini yang kapan ubah dan atau satu di pada ada hasil dari untuk dengan itu dalam".split()
        for w in words
    )
    return "English" if en > ind else "Indonesian" if ind > en else previous


def message(lang, en, idn, my):
    return {"English": en, "Indonesian": idn, "Malay": my}.get(lang, en)


def mismatch(body, lang):
    text = QUOTED.sub(" ", body.lower())
    terms = re.findall(r"[a-z]+", text)

    def score(lexicon):
        return sum(w in lexicon.split() for w in terms)

    en = score(
        "the this that and are by is in of were may can has with for it was from to"
    )
    ind = score(
        "yang dan adalah di dalam dari untuk pada tersebut itu dengan harus dapat oleh telah tidak perlu"
    )
    return (
        (ind >= 2 and ind > en * 2) if lang == "English" else (en >= 3 and en > ind * 2)
    )


# The number remains numeric for plots and spreadsheets. Only the cited
# phrase can set a comparison operator, never an arbitrary model field.
_BOUNDS = [
    (
        "≤",
        r"no more than|at most|up to|a maximum of|paling banyak|paling lama|maksimal|maksimum|hingga",
    ),
    (
        "≥",
        r"no less than|at least|a minimum of|sekurang-kurangnya|sedikitnya|minimal|minimum",
    ),
    (">", r"more than|over|lebih dari(?:pada)?|melebihi"),
    ("<", r"less than|fewer than|under|kurang dari(?:pada)?"),
    (
        "≈",
        r"nearly|about|around|almost|approximately|roughly|estimated at|hampir|sekitar|kira-kira|cerca de",
    ),
]


def _bound(prefix):
    prefix = " ".join(prefix[-60:].lower().split())
    for sign, wording in _BOUNDS:
        if re.search(r"\b(?:" + wording + r")$", prefix):
            return sign
    return ""


def _verified_number(point, excerpt):
    """Return a sourced qualifier, an empty string for exact, or None if unsafe."""
    value = point.get("value")
    quote = point.get("quote")
    if type(value) not in (int, float) or abs(value) > 1e15 or not math.isfinite(value):
        return None
    if not isinstance(quote, str) or not 1 <= len(quote) <= 450 or quote not in excerpt:
        return None
    offset = excerpt.index(quote)
    bounds = set()
    for match in re.finditer(r"(?<![\w.,])[-−]?\d+(?:[.,]\d+)*(?!\w)", quote):
        tok = match[0].replace("−", "-")
        if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", tok):
            tok = tok.replace(",", "")
        elif (
            type(value) is int
            and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", tok)
            and re.match(r"\s+(?:temuan|laporan|kasus)\b", quote[match.end() :], re.I)
        ):
            tok = tok.replace(".", "")
        elif "," in tok and "." not in tok:
            tok = tok.replace(",", ".")
        try:
            if float(tok) != value:
                continue
        except ValueError:
            continue
        start = offset + match.start()
        prefix = excerpt[max(0, start - 60) : start]
        if re.search(r"(?i)\b(pasal|article|section|no\.?)\s+$", prefix):
            continue
        if prefix and (prefix[-1].isdigit() or re.search(r"\d[.,]$", prefix)):
            continue
        if re.match(r"(?:[.,]?\d)", excerpt[offset + match.end() :]):
            continue
        bounds.add(_bound(prefix))
    return bounds.pop() if len(bounds) == 1 else None


def grounded(point, excerpt):
    return _verified_number(point, excerpt) is not None


def charts(points, sources):
    """Only validated observations in one metric, unit, population and period can share axes."""
    by_id = {s["id"]: s["excerpt"] for s in sources}
    buckets = defaultdict(dict)
    rejected = set()
    for p in points[:60]:
        if not isinstance(p, dict) or not all(
            isinstance(p.get(k), str) and 0 < len(p[k].strip()) <= 150
            for k in (
                "source",
                "label",
                "unit",
                "period",
                "metric",
                "population",
                "kind",
            )
        ):
            continue
        bound = _verified_number(p, by_id.get(p["source"], ""))
        if p["kind"] not in ("time", "category", "single") or bound is None:
            continue
        if p["unit"] == "%" and not 0 <= p["value"] <= 100:
            continue
        key = tuple(
            p[k].strip() for k in ("metric", "unit", "population", "period", "kind")
        )
        label = p["label"].strip().casefold()
        prior = buckets[key].get(label)
        if prior and (p["value"] != prior["value"] or bound != prior.get("bound", "")):
            rejected.add(key)
        buckets[key][label] = {k: p[k] for k in ("label", "value", "source", "quote")}
        if bound:
            buckets[key][label]["bound"] = bound
    groups = []
    for key, items in buckets.items():
        if key in rejected:
            continue
        metric, unit, population, period, kind = key
        data = list(items.values())
        style = (
            "figure"
            if len(data) == 1
            else "line"
            if kind == "time" and len(data) >= 3
            else "bar"
        )
        groups.append(
            dict(
                metric=metric,
                unit=unit,
                population=population,
                period=period,
                kind=style,
                points=data,
            )
        )
    return groups
