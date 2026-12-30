"""Recognize explicit consecutive calendar observations, never arbitrary digits."""

import re
from .contract import message

MONTHS = {
    "English": "January February March April May June July August September October November December".split(),
    "Indonesian": "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split(),
    "Malay": "Januari Februari Mac April Mei Jun Julai Ogos September Oktober November Disember".split(),
}
MONTH_NUMBER = {m.lower(): i for names in MONTHS.values() for i, m in enumerate(names)}
POINT = re.compile(
    r"\b("
    + "|".join(MONTH_NUMBER)
    + r")\s*[:=]?\s+(\d{1,9}|not recorded|unavailable|missing|n/a|tidak tercatat|tiada data)(?!\w|[.,]\d|\s*%)",
    re.I,
)
JOIN = re.compile(r"\s*[,;|]\s*(?:(?:and|dan)\s+)?", re.I)


def calendars(sources, lang):
    """Accept one unambiguous inline series with a year and explicit count context."""
    results = []
    for s in sources:
        excerpt = s["excerpt"]
        rows = list(POINT.finditer(excerpt))
        if not 2 <= len(rows) <= 12:
            continue
        if any(
            not JOIN.fullmatch(excerpt[left.end() : right.start()])
            for left, right in zip(rows, rows[1:])
        ):
            continue
        order = [MONTH_NUMBER[row[1].lower()] for row in rows]
        if order != sorted(set(order)):
            continue
        before = excerpt[max(0, rows[0].start() - 220) : rows[0].start()]
        years = set(re.findall(r"\b(?:19|20)\d\d\b", before))
        if len(years) != 1:
            continue
        match = re.search(
            r"\b([\w-]+)\s+(?:received|counted|recorded|reported|processed|filed|diterima|dicatat|diproses)\s+(?:in|pada|dalam)?\s*[:=]?\s*$",
            before,
            re.I,
        )
        if not match:
            continue
        numeric = [(i, row) for i, row in zip(order, rows) if row[2].isdigit()]
        if len(numeric) < 2:
            continue
        unit = match[1]
        title = message(lang, "Monthly count", "Jumlah bulanan", "Bilangan bulanan")
        if lang != "English":
            unit = message(lang, "count", "jumlah", "bilangan")
        group = dict(
            source=s["id"],
            metric=title,
            unit=unit,
            population=s["title"][:140],
            period=next(iter(years)),
            kind="time" if len(numeric) == order[-1] - order[0] + 1 else "category",
        )
        points = [
            dict(group, label=MONTHS[lang][i], value=int(row[2]), quote=row[0])
            for i, row in numeric
        ]
        first, last = points[0]["value"], points[-1]["value"]
        results.append(
            dict(
                points=points,
                change=last - first,
                percent=round((last - first) * 100 / first, 2) if first else None,
                missing=[
                    MONTHS[lang][j]
                    for j in range(order[0], order[-1] + 1)
                    if j not in {k for k, _ in numeric}
                ],
            )
        )
    return results


def review_changes(calendar):
    """Show the verifier the exact operands for changes, including intermediate months."""
    for group in calendar:
        rows = group["points"]
        pairs = [(rows[0], rows[-1])]
        # Without every month, only an endpoint comparison is safe.
        if len(rows) > 2 and not group["missing"]:
            pairs.extend(zip(rows, rows[1:]))
        changes = []
        for left, right in pairs:
            start, end = left["value"], right["value"]
            changes.append(
                dict(
                    start=left["label"],
                    end=right["label"],
                    baseline=start,
                    final=end,
                    difference=end - start,
                    percent=round(100 * (end - start) / start, 2) if start else None,
                )
            )
        yield dict(group, calculations=changes)


def eligible_calendars(calendar, blocks):
    points = []
    for group in calendar:
        rows = group["points"]
        text = " ".join(b["text"] for b in blocks if rows[0]["source"] in b["refs"])
        if all(
            re.search(r"(?<![\d.,])" + str(p["value"]) + r"(?!\d|[.,]\d)", text)
            for p in rows
        ):
            points.extend(rows)
    return points


def reviewed_points(result, good, blocks):
    """A single set of units, period and population applies to an entire series."""
    series = result.get("series")
    if isinstance(series, list):
        for group in series[:12]:
            if not isinstance(group, dict) or not isinstance(group.get("points"), list):
                continue
            common = {
                k: group.get(k)
                for k in ("metric", "unit", "period", "population", "kind")
            }
            for item in group["points"][:36]:
                if not isinstance(item, list) or len(item) != 5:
                    continue
                j, source, label, value, quote = item
                if type(j) == int and j in good and source in blocks[j]["refs"]:
                    yield dict(
                        common, source=source, label=label, value=value, quote=quote
                    )
    measures = result.get("measures")
    if isinstance(measures, list):
        for point in measures[:60]:
            if not isinstance(point, dict):
                continue
            j = point.get("block")
            if (
                type(j) == int
                and j in good
                and point.get("source") in blocks[j]["refs"]
            ):
                yield point


def singles(sources, blocks, lang):
    """Fallback for a lone literal count and its period in a short cited record."""
    values = []
    for s in sources:
        text = s["excerpt"]
        if len(text) > 450:
            continue
        statement = " ".join(b["text"] for b in blocks if s["id"] in b["refs"])
        dates = list(re.finditer(r"\b(?:Q[1-4]\s+)?(?:19|20)\d\d\b", text, re.I))
        if len(dates) != 1:
            continue
        counts = list(
            re.finditer(
                r"(?<![\w.,-])\d+(?!\w|[.,]\d)",
                text[: dates[0].start()]
                + " " * len(dates[0][0])
                + text[dates[0].end() :],
            )
        )
        if len(counts) != 1:
            continue
        n = counts[0]
        if re.search(
            r"(?:article|section|pasal|no\.?|page|version|model|number|form)\s*$",
            text[: n.start()],
            re.I,
        ):
            continue
        match = re.match(
            r"\d+\s+([^\W\d_]+(?:[ -][^\W\d_]+){0,3})(?=[,.\n]|$)", text[n.start() :]
        )
        if not match or match[0].casefold() not in statement.casefold():
            continue
        label = match[1]
        if label.casefold() in MONTH_NUMBER:
            continue
        values.append(
            dict(
                metric=label,
                unit=message(lang, "count", "jumlah", "bilangan"),
                population=s["title"][:140],
                period=dates[0][0],
                kind="single",
                source=s["id"],
                label=label,
                value=int(n[0]),
                quote=match[0],
            )
        )
    return values if len(values) == 1 else []


def supported_points(measures, calendar, sources, blocks, lang):
    conflict = re.compile(
        r"\b(conflict(?:ing|s)?|discrepanc(?:y|ies)|unresolved (?:dispute|discrepancy|difference|conflict)|contradict(?:ory|ion|ing)?|inconsistent|disputed|disagree|bertentangan|tidak konsisten|berselisih|bercanggah|tidak selaras|berbeza-beza)\b",
        re.I,
    )
    # A dispute can be disclosed in the next paragraph, with a different
    # citation. Dropping only the latter would silently endorse the former.
    # Unless we can isolate independent groups, withhold the visual.
    if any(conflict.search(b["text"]) for b in blocks):
        return []
    cited = {ref for b in blocks for ref in b["refs"]}
    if any(
        s["id"] in cited
        and re.search(
            r"\b(?:conflict|discrepancy|dispute) (?:is |remains )?unresolved\b",
            s["excerpt"],
            re.I,
        )
        for s in sources
    ):
        return []
    computed = eligible_calendars(calendar, blocks) or singles(sources, blocks, lang)
    seen = {p["source"] for p in computed}
    result = computed + [
        p
        for p in measures
        if isinstance(p.get("source"), str) and p["source"] not in seen
    ]
    return result


def with_changes(blocks, calendar, question, lang):
    """Attach reproducible end-to-end arithmetic before review, never after it."""
    if not re.search(
        r"trend|month.by.month|monthly|change|perubahan|bulanan|tren\b", question, re.I
    ) or re.search(
        r"only|without (?:percent|change)|no percent|tanpa pers|hanya", question, re.I
    ):
        return blocks
    result = list(blocks)
    for group in calendar:
        points = eligible_calendars([group], blocks)
        if not points or group["percent"] is None:
            continue
        first, last = points[0], points[-1]
        ref = first["source"]
        cited = [i for i, b in enumerate(blocks) if ref in b["refs"]]
        text = " ".join(blocks[i]["text"] for i in cited)
        if re.search(
            r"(?<![\d.])" + re.escape(f"{abs(group['percent']):g}") + r"\s*%", text
        ):
            continue
        if re.search(
            "discrepanc|conflict|disagree|contradict|bertentangan|bercanggah",
            text,
            re.I,
        ):
            continue
        delta = f"{group['change']:+d}"
        percent = f"{group['percent']:+g}%"
        before, after = first["label"], last["label"]
        note = message(
            lang,
            f"Change from {before} to {after}",
            f"Perubahan dari {before} hingga {after}",
            f"Perubahan dari {before} hingga {after}",
        )
        result.append(
            dict(
                text=f"{note}: {last['value']} − {first['value']} = {delta} ({percent}).",
                refs=[ref],
            )
        )
    return result
