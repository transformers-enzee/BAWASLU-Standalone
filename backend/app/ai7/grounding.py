"""Small, deterministic contradiction checks at the existing review boundary."""

import re

CHANGE = re.compile(
    r"\b(?:(?P<up>increased|rose|grew|meningkat|naik)|(?P<down>decreased|declined|fell|turun|menurun))"
    r"\s+(?:from|dari)\s+(?P<a>\d+(?:[.,]\d+)*)"
    r"(?:\s*\((?:19|20)\d\d\))?\s+(?:to|ke|menjadi)\s+(?P<b>\d+(?:[.,]\d+)*)"
    r"(?!\d|[.,]\d)",
    re.I,
)

MEETING_TIME = re.compile(
    r"\b(?:rapat(?: pleno)?|pleno|sidang|meeting|hearing|plenary)"
    r"(?: (?:ini|itu|tersebut|awal|pertama|kedua|itself|must|shall|is|be|completed|held|convened|takes|place|wajib|harus|dilaksanakan|dilakukan|diselenggarakan|diadakan)){0,7}"
    r" (?:within|no later than|paling (?:lama|lambat)|maksimal|dalam(?: waktu)?) (?:\d+|one|two|three|four|five|six|seven|fourteen)\b",
    re.I,
)


def contradiction(block, sources, lang):
    text = block["text"]
    thousands, decimal = (",", ".") if lang == "English" else (".", ",")
    for m in CHANGE.finditer(text):
        if re.search(
            r"(?:did not|tidak|never)\s*$",
            text[max(0, m.start() - 12) : m.start()],
            re.I,
        ):
            continue
        end = m.end()
        if re.match(
            r"\s*(?:million|billion|thousand|ribu|juta|miliar)\b", text[end:], re.I
        ):
            continue

        def parse(x):
            return float(x.replace(thousands, "").replace(decimal, "."))

        try:
            a, b = parse(m["a"]), parse(m["b"])
        except ValueError:
            continue
        if (m["up"] and b <= a) or (m["down"] and b >= a):
            return "The stated direction contradicts the two numbers. Check the source, period, units, and recompute direction."
    laws = [
        s["excerpt"]
        for s in sources
        if s["id"] in block["refs"] and s.get("primary") and not s.get("decision")
    ]
    if laws and re.search(
        r"\b(?:extend(?:able|ed) by|an additional) (\d+) (?:working |business )?days|\b\d+ hari(?: kerja)? tambahan\b|\b(?:diperpanjang|ditambah) (?:selama )?\d+ hari",
        text,
        re.I,
    ):
        if any(
            re.search(r"paling lama \d+ \([^)]+\) Hari setelah", line, re.I)
            and len(re.findall(r"paling lama \d+", line)) > 1
            for law in laws
            for line in law.splitlines()
        ):
            return "Verify the time anchor. A longer maximum measured from the same event is a total limit, not an additional period."
    if laws and MEETING_TIME.search(text):
        provisions = re.split(
            r"(?=Pasal \d+ \(1\))|(?<=\.) (?=\(\d+\))", " ".join(laws)
        )
        if not any(
            re.search(r"\b(rapat|pleno|sidang)\b", p, re.I)
            and re.search(r"paling (lama|lambat)|dalam waktu", p, re.I)
            for p in provisions
        ):
            return "No cited operative clause sets this meeting deadline. Name the activity actually timed by the provision, its trigger and its duration. Describe the meeting separately by sequence and decision without assigning that duration to it."
    return ""


def request_focus(question):
    if re.match(r"^(?:why\b|kenapa\b|mengapa\b|what caused\b)", question.strip(), re.I):
        return "Check whether the cited record documents a cause. If it only measures change, say directly that the evidence does not explain the cause. Identify the evidence needed. No guesses, candidate causes, or speculation even with hedges. Do not restate the whole analysis."

    if re.search(
        r"\b(today|nowadays|currently|at present|saat ini|sekarang|kini)\b",
        question,
        re.I,
    ):
        return "Answer the present-day question explicitly. If observations only concern earlier periods, lead with what cannot be decided today and identify the recent comparable evidence needed, then give the historical findings."
    return ""
