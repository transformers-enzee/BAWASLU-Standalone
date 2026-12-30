"""Bounded arithmetic from explicit premises, independent of external evidence."""

import re
from .contract import message

HYPOTHESIS = re.compile(
    r"\b(?:hypothetical|hypothesis|suppose|imagine|assume|fictional|illustrative|hipotetis|hipotesis|andaikan|misalkan|seandainya)\b",
    re.I,
)
CALC = re.compile(
    r"\b(?:recalculate|calculate|calculation[s]?|arithmetic|computed?|completion|closure|completed|split|distributions?|percentages?|hitung\w*|kira\w*|selesai|penyelesaian|persentase|peratus)\b",
    re.I,
)
EXTERNAL = re.compile(
    r"\b(?:legal|law|regulation|statute|perbawaslu|pasal|hukum|verify|research|search|sources?|studies|evidence|official|actual data|real.world|current|latest|resmi|terkini|sumber|bukti)\b",
    re.I,
)
STATISTICS = re.compile(
    r"\b(?:statistics?|statistik|angka|temuan|laporan|breakdown|registrations?|registered|diregistrasi|cross.check|percentages?|case counts?|reporting date|reconcile|dataset[s]?|denominator[s]?|proportions?)\b",
    re.I,
)
AUDIT = re.compile(
    r"\b(?:audit|reopen|cross.check|revisit|re.examine|periksa kembali)\b", re.I
)


def self_contained(q, history):
    # Never discard an independent request for factual verification or legal advice.
    task = re.sub(
        r"\b(?:(?:(?:earlier|prior|previous) (?:reply|answer|response) (?:used|gave|included|introduced|cited) (?:real|official))|(?:do not|don't|without|no|tanpa|jangan) (?:introduce |use |consult |any |using |look up |external |web |additional )*(?:statistics|sources?|research|data|evidence|sumber))\b",
        "",
        q,
        flags=re.I,
    )
    if EXTERNAL.search(task):
        return False
    if (
        history
        and CALC.search(q)
        and re.search(r"\b(previous|that|earlier|tadi|sebelumnya|itu)\b", q, re.I)
    ):
        if any(HYPOTHESIS.search(b["text"]) for b in history[-1].get("blocks", [])):
            return True
    if HYPOTHESIS.search(q):
        return bool(
            CALC.search(q)
            or re.search(
                r"\b(example|contoh|scenario[s]?|numbers?|figures?|cases?)\b", q, re.I
            )
        )
    supplied = re.search(
        r"\b(?:given|using only|based only|provided|supplied|these numbers|berdasarkan angka|hanya)\b",
        q,
        re.I,
    )
    if CALC.search(q) and (
        (supplied or re.search(r"\b(?:calculate|hitung|kira)\b", q, re.I))
        and len(re.findall(r"(?<![\w.])(?!(?:19|20)\d{2}\b)\d+\b", q)) >= 2
    ):
        return True
    return bool(
        history
        and CALC.search(q)
        and re.search(
            r"\b(previous|you|those|these|that|same|tadi|sebelumnya|itu)\b", q, re.I
        )
        and (
            history[-1].get("trace", {}).get("premises_only")
            or HYPOTHESIS.search(history[-1].get("question", ""))
        )
    )


# Only infer a two-group allocation for explicit, exact whole counts and one
# aggregate rate. Decline approximate, conditional or ambiguous premises.
PAIR = re.compile(
    r"(?<![\d.,-])(\d{1,9})\s+([a-z][\w-]*(?: [a-z][\w-]*){0,2}?)\s*,?\s*(?:(?:and|dan|serta|&)\s+)?(\d{1,9})\s+([a-z][\w-]*(?: [a-z][\w-]*){0,2}?)(?=[,.;:?!]|$|\s+(?:with|and|at|overall|dan|dengan|in|of|were|are|have|had)\b)",
    re.I,
)
RATE = re.compile(
    r"(?<![\d.,-])(\d{1,3})\s*(?:%|percent\b|per cent\b|persen\b|peratus\b)", re.I
)
UNCERTAIN = re.compile(
    r"\b(?:about|around|approximately|roughly|at least|nearly|up to|sekitar|kira-kira|overlap\w*|masing.masing|respectively|each|per category|more than|less than|rounded|per group)\b|[<>≈]",
    re.I,
)
COMPLETION = re.compile(
    r"\b(?:completion|completed|closed|closure|resolved|resolution|selesai|diselesaikan|penyelesaian)\b",
    re.I,
)


def allocation(text):
    pair = PAIR.search(text)
    rates = RATE.findall(text)
    if (
        not pair
        or len(rates) != 1
        or not COMPLETION.search(text)
        or re.search(
            r"\b(?:growth|increase|decrease|reduction|more|fewer|faster|slower|only the first|only the second|of the first|of the second|per cent change|penurunan|peningkatan)\b",
            text,
            re.I,
        )
        or UNCERTAIN.search(text)
        or any(
            re.search(
                r"\bof (?:the )?" + re.escape(label) + r"\b",
                text[RATE.search(text).end() :],
                re.I,
            )
            for label in [pair[2], pair[4]]
        )
    ):
        return None
    # A date, additional category count or second measure makes inference unsafe.
    if len(re.findall(r"\d+", text)) != 3 or pair[2].lower() == pair[4].lower():
        return None
    a, b, rate = int(pair[1]), int(pair[3]), int(rates[0])
    if min(a, b) <= 0 or rate > 100 or (a + b) * rate % 100:
        return None
    done = (a + b) * rate // 100
    low, high = max(0, done - b), min(a, done)
    middle = round(a * rate / 100)
    if high - low >= 2:
        middle = max(low + 1, min(high - 1, middle))
    return dict(
        groups=[[pair[2], a], [pair[4], b]],
        total=a + b,
        percent=rate,
        completed=done,
        remaining=a + b - done,
        possible_splits=[[x, done - x] for x in sorted({low, middle, high})],
        unique=low == high,
    )


def premises(q, prior):
    challenged = bool(
        prior
        and re.search(r"\b(?:previous|earlier|you|why|tadi|sebelumnya)\b", q, re.I)
        and not re.search(
            r"\b(?:instead|new figures|change to|replace|corrected inputs)\b", q, re.I
        )
    )
    current = allocation(q)
    if (
        challenged
        and re.search(
            r"\b(?:why|how did|assumed?|justify|exactly|mengapa|kenapa)\b", q, re.I
        )
        and not re.search(r"\b(?:given|involving|suppose|using)\b", q, re.I)
    ):
        current = None
    if current:
        return current
    if (
        not prior
        or len(RATE.findall(q)) > 1
        or (
            PAIR.search(q)
            and not re.search(
                r"\b(?:previous|you|why|earlier|tadi|sebelumnya)\b", q, re.I
            )
        )
    ):
        return None
    for turn in reversed(prior):
        # Only prior explicit examples can supply inputs. Never recover a third
        # party statistic or silently override a new percentage.
        question = turn["question"]
        if not PAIR.search(question):
            for block in turn.get("blocks", []):
                if HYPOTHESIS.search(block["text"]) and not block.get("refs"):
                    result = allocation(block["text"])
                    if result and all(
                        int(x) == result["percent"] for x in RATE.findall(q)
                    ):
                        return result
        if HYPOTHESIS.search(question) or turn.get("trace", {}).get("premises_only"):
            result = allocation(question)
            if result and all(int(x) == result["percent"] for x in RATE.findall(q)):
                return result
            if PAIR.search(question):
                break
    return None


def outcome(facts, lang):
    done, left = facts["completed"], facts["remaining"]
    return message(
        lang,
        f"Assuming distinct groups and an exact overall rate, {done} are complete and {left} remain open.",
        f"Dengan asumsi kelompok terpisah dan persentase keseluruhan tepat, {done} selesai dan {left} belum selesai.",
        f"Dengan andaian kumpulan berasingan dan kadar keseluruhan tepat, {done} selesai dan {left} belum selesai.",
    ) + (
        ""
        if facts["unique"]
        else message(
            lang,
            " The split by group is unknown.",
            " Jumlah yang selesai per kelompok belum diketahui.",
            " Bilangan yang selesai mengikut kumpulan tidak diketahui.",
        )
    )


def visual(facts, lang):
    label = message(
        lang,
        "Calculation from stated inputs",
        "Perhitungan dari data yang diberikan",
        "Pengiraan berdasarkan angka yang diberikan",
    )
    source = dict(
        id="CALC", group="calculation", title=label, excerpt=outcome(facts, lang)
    )
    names = message(
        lang,
        ["Completed", "Open"],
        ["Selesai", "Belum selesai"],
        ["Selesai", "Belum selesai"],
    )
    points = [
        dict(label=name, value=facts[key], source="CALC", quote=source["excerpt"])
        for name, key in zip(names, ("completed", "remaining"))
    ]
    return source, dict(
        kind="bar",
        partition=True,
        metric=label,
        unit=message(lang, "count", "jumlah", "bilangan"),
        population=str(facts["total"]),
        period=message(lang, "Scenario", "Skenario", "Senario"),
        points=points,
    )


def table_error(blocks):
    """Check explicit additive totals only for count columns, excluding nested rows."""
    for block in blocks:
        for table in re.findall(
            r"(?:^\s*\|[^\n]+\|[ \t]*(?:\n|$)){3,}", block["text"], re.M
        ):
            rows = [
                [cell.strip(" *") for cell in line.strip().strip("|").split("|")]
                for line in table.strip().splitlines()
            ]
            if len(rows) < 4 or not re.fullmatch(
                "total|jumlah keseluruhan|grand total", rows[-1][0], re.I
            ):
                continue
            if any(
                re.search(r"total|subtotal|of which|termasuk", r[0], re.I)
                for r in rows[2:-1]
            ):
                continue
            for col in zip(*rows):
                if not re.fullmatch(
                    r"count|number|jumlah|bilangan|cases|kasus|kes|completed|open|selesai|belum selesai",
                    col[0],
                    re.I,
                ):
                    continue
                if all(v.isdigit() and v.isascii() and len(v) < 13 for v in col[2:]):
                    delta = int(col[-1]) - sum(map(int, col[2:-1]))
                    if delta and not re.search(
                        r"gap|unexplained|overlap|difference|unaccounted|selisih|perbezaan|jurang|tidak sesuai|tidak sepadan",
                        block["text"],
                        re.I,
                    ):
                        return f"Check {col[0]} total minus components ({delta}). Explain the gap or overlapping rows explicitly. Never invent missing cases."
    return ""


STAT_POLICY = """Check evidence at the passage level. For each figure bind the event, jurisdiction, population, unit, processing stage, denominator and cutoff. Distinguish national general elections (Pemilu) and regional elections (Pilkada, Pemilihan). An article can discuss both. Never transfer a date between paragraphs or treat publication as a cutoff. Exclude unrelated datasets. Compare only equivalent measures. Distinguish allegations, intake, registration, disposition, confirmation and completion. Reconcile totals and categories including non-violations, check for overlaps, and flag exact unexplained differences without assigning status. A repeated release is not independent corroboration. State where independent support is missing. Keep the explanation concise, name alternatives to causal interpretations, and tie any requested recommendation to an observed limitation. Use a single complete Markdown table per block when requested, with a header and separator on distinct lines. Keep unlike dimensions in separate tables. Do not duplicate the conclusion or describe how to draw charts."""
MATH_POLICY = """Use only stated premises. Preserve the original example and replace earlier assistant errors with a clear correction. Label invented examples hypothetical. Do not assert real-world outcomes. Use the supplied arithmetic checks where applicable. Always state completed and remaining counts in plain digits when arithmetic is supplied. Explicitly state the split is unknown unless unique. A single aggregate rate does not establish equal category rates. Distinguish known totals, feasible bounds, unknowns and illustrative allocations. Only include scenarios when requested, using one row per feasible split, with counts and a concrete implication for each. Avoid restating the table in prose. When challenged, state the assumption that would justify the earlier allocation and whether it was provided. Do not infer effectiveness or causes from volumes. Label assumptions, mention conflicting or insufficient inputs, and justify any recommendation. Use one complete Markdown table block with separate lines when requested, no plotting instructions. Use empty refs."""
# Keep each record local to one source and one contiguous status breakdown.
COUNT = r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3}){1,3}|\d{1,10})(?!\d|[.,]\d)"
STATUS = re.compile(
    COUNT
    + r"\s+(?:(?:kasus|cases?|reports?|laporan)\s+)?(?:(?:were|are|telah|masih|dalam|the)\s+)*(tidak diregistrasi|tidak diregister|not registered|unregistered|registered|diregistrasi|diregister|proses registrasi|pending registration)\b",
    re.I,
)
INTAKE = re.compile(
    COUNT
    + r"\s+(?:temuan|findings?)\s+(?:dan|and)\s+"
    + COUNT
    + r"\s+(?:laporan|reports?)\b",
    re.I,
)


def reconciliation(sources):
    checks = []
    for s in sources:
        excerpt = s["excerpt"]
        for pair in INTAKE.finditer(excerpt):
            nearby = excerpt[pair.end() : pair.end() + 350].split("…")[0]
            # Stop before another comparison, without joining across records.
            nearby = re.split(
                r"\b(?:compared|comparison|whereas|dibandingkan|sedangkan pada)\b",
                nearby,
                flags=re.I,
            )[0]
            if INTAKE.search(nearby):
                continue

            def count(v):
                return int(v.replace(",", "").replace(".", ""))

            statuses = {}
            for n, status in STATUS.findall(nearby):
                kind = (
                    "excluded"
                    if status.lower().startswith(("tidak", "unregistered", "not "))
                    else "pending"
                    if status.lower().startswith(("proses", "pending"))
                    else "registered"
                )
                if kind in statuses:
                    statuses = {}
                    break
                statuses[kind] = count(n)
            if {"registered", "excluded"} <= statuses.keys():
                total = sum(map(count, pair.groups()))
                context = excerpt[max(0, pair.start() - 240) : pair.start()]
                labels = re.findall(
                    r"\b(pemilu|pilkada|pemilihan serentak|regional election|general election)(?: tahun)?\s*((?:19|20)\d\d)?",
                    context,
                    re.I,
                )
                event = ""
                if labels:
                    label, year = labels[-1]
                    event = (
                        (
                            "Pemilu"
                            if label.casefold() in ("pemilu", "general election")
                            else "Pilkada"
                        )
                        + " "
                        + year
                    )
                    event = event.strip()
                checks.append(
                    dict(
                        source=s["id"],
                        intake=total,
                        pair=list(map(count, pair.groups())),
                        quote=pair.group(0),
                        event=event,
                        status_subtotal=sum(statuses.values()),
                        statuses=statuses,
                        difference=total - sum(statuses.values()),
                        rule="Conditional on shared scope and exclusive counts. Check scope first. Never label this difference pending.",
                    )
                )
    return checks[:8]


def allocation_error(blocks, facts):
    """Never represent an illustrative allocation as measured subgroup outcomes."""
    if not facts or not blocks:
        return ""
    text = " ".join(b["text"] for b in blocks)
    if not all(
        re.search(r"(?<![\d.,])" + str(facts[key]) + r"(?!\d)", text)
        for key in ("completed", "remaining")
    ):
        return "State the computed completed and remaining counts explicitly using plain digits."
    if not facts["unique"] and not re.search(
        r"unknown|cannot|can't|undetermined|not (?:known|given|provided|determined|specified|established|possible|justified|supported|infer|deduc|unique)|no unique|insufficient|uncertain|could vary|not enough|cannot be inferred|tidak|belum diketahui|tak dapat|andaian|tidak semestinya",
        text,
        re.I,
    ):
        return "State that the category split is unknown. Only a hypothetical scenario can use equal rates."
    return ""


def totals_in(text):
    """Normalize thousands separators only in integer-count comparisons."""
    return {int(v.replace(",", "").replace(".", "")) for v in re.findall(COUNT, text)}


def with_subtotals(blocks, checks, lang):
    """Add missing arithmetic only to the matching evidence, before review."""
    result = list(blocks)
    for check in checks:
        ref = check["source"]
        matching = [b for b in result if ref in b["refs"]]
        numbers = totals_in(" ".join(b["text"] for b in matching))
        parts = list(check["statuses"].values())
        if not set(parts).issubset(numbers) or check["intake"] not in numbers:
            continue
        subtotal = sum(parts)
        diff = check["intake"] - subtotal
        if subtotal in numbers and (not diff or abs(diff) in numbers):
            continue
        title = message(
            lang,
            "Listed registration statuses",
            "Status registrasi yang dicantumkan",
            "Status pendaftaran yang disenaraikan",
        )
        line = title + " · " + " + ".join(map(str, parts)) + " = " + str(subtotal) + "."
        if diff:
            line += f" {check['intake']} − {subtotal} = {diff}. " + message(
                lang,
                "If these counts cover the same population without overlap, the difference is unexplained. It does not establish pending or resolved cases.",
                "Jika cakupannya sama dan tidak tumpang tindih, selisih ini belum terjelaskan. Status penyelesaian tidak dapat disimpulkan.",
                "Jika skopnya sama dan tiada pertindihan, perbezaan ini belum dijelaskan. Status penyelesaian tidak dapat ditentukan.",
            )
        result.append(dict(text=line, refs=[ref]))
    return result


def scope_error(block, checks):
    """Do not let a joint citation turn separate event totals into a trend."""
    selected = [c for c in checks if c["source"] in block["refs"] and c["event"]]
    if len({c["event"] for c in selected}) < 2:
        return ""
    text = block["text"]
    values = totals_in(text)
    represented = {
        c["event"]
        for c in selected
        if c["intake"] in values or set(c["pair"]) <= values
    }
    # The same numeric table can legitimately display two named events side by side.
    general = bool(re.search(r"\b(?:pemilu|general election)\b", text, re.I))
    regional = bool(
        re.search(r"\b(?:pilkada|pemilihan serentak|regional election)\b", text, re.I)
    )
    if len(represented) > 1 and (
        general != regional or ("|" in text and not (general and regional))
    ):
        return "Separate the figures by named election and reporting scope. Never present different events as updates of one dataset."
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if re.search(
            r"\b(?:not|cannot|can't|no|tidak|bukan|invalid|misleading|incorrect|wrong|mistake|unjustified)\b",
            sentence,
            re.I,
        ):
            continue
        if re.search(
            r"\b(?:increase[ds]?|grew|rose|declined|decreased|fell|meningkat|berkurang|menurun|updates? over time|ongoing (?:case )?registration|reporting updates?)\b",
            sentence,
            re.I,
        ):
            return (
                "These counts belong to different elections. Do not infer a time trend."
            )
    return ""


def intake_visual(checks, blocks, lang):
    """A sourced bar chart is safe for a single, explicitly cited intake pair."""
    if any(
        re.search(
            r"\b(?:conflict(?:ing)?|disputed|contradictory|inconsistent intake|bertentangan|bercanggah)\b",
            b["text"],
            re.I,
        )
        for b in blocks
    ):
        return None
    groups = []
    for c in checks:
        if not c["event"] or any(
            x["event"] == c["event"] and x["pair"] != c["pair"] for x in checks
        ):
            continue
        cited = " ".join(b["text"] for b in blocks if c["source"] in b["refs"])
        if not set(c["pair"]).issubset(totals_in(cited)):
            continue
        if not re.search(r"\b(?:findings?|temuan)\b", cited, re.I) or not re.search(
            r"\b(?:reports?|laporan)\b", cited, re.I
        ):
            continue
        groups.append(c)
    if len(groups) != 1:
        return None
    c = groups[0]
    return dict(
        kind="bar",
        partition=True,
        metric=message(lang, "Intake by origin", "Asal kasus", "Asal kes"),
        unit=message(lang, "count", "jumlah", "bilangan"),
        population=c["event"],
        period=message(lang, "Source snapshot", "Data sumber", "Data sumber"),
        points=[
            dict(source=c["source"], label=label, value=value, quote=c["quote"])
            for label, value in zip(("Temuan", "Laporan"), c["pair"])
        ],
    )
