"""Public primary sources, indexed by instrument. Never used in private-only modes."""

import json
from pathlib import Path
import re


def applicable(query):
    q = query.casefold()
    if not re.search(
        r"\b(law|legal|regulation|statute|article|pasal|hukum|peraturan|perbawaslu|undang-undang)\b",
        q,
    ):
        return []
    results = []
    for path in sorted(Path(__file__).with_name("references").glob("*.json")):
        doc = json.loads(path.read_text())
        named = any(name in q for name in doc["aliases"])
        subject = set(re.findall(r"\w+", q)) & set(doc["topics"])
        if not named and not (len(subject) >= 2 and doc["issuer"].casefold() in q):
            continue
        if named and re.search(r"\b(?:19|20)\d\d\b", q) and str(doc["year"]) not in q:
            continue
        if named:
            numbers = re.findall(r"(?:nomor|no\.?|regulation|perbawaslu)\s*(\d+)", q)
            if numbers and str(doc["number"]) not in numbers:
                continue
        results.append(doc)
    return results


def sources(query):
    rows = []
    for doc in applicable(query):
        if re.search(
            r"\b(case example|example|precedent|judgment|decision|kasus|contoh|putusan)\b",
            query,
            re.I,
        ):
            for case in doc.get("decisions", []):
                rows.append(
                    dict(
                        group="web",
                        title=case["title"],
                        url=case["source"] + "#page=" + str(case["page"]),
                        locator=case["locator"],
                        excerpt=case["excerpt"],
                        published_at=case["issued"],
                        basis="Case record and order. Distinguish different proceedings and their outcomes.",
                        primary=True,
                        decision=True,
                    )
                )
        groups = []
        for number, item in doc["articles"].items():
            text = item["text"].strip()
            # Long definitions are split at clause boundaries.
            for start in range(0, len(text), 3700):
                fragment = text[start : start + 3700]
                if not groups or len(groups[-1]["excerpt"]) + len(fragment) > 4160:
                    groups.append(dict(page=item["page"], first=number, excerpt=""))
                g = groups[-1]
                g.update(last=number, excerpt=(g["excerpt"] + "\n" + fragment).strip())
        for group in groups:
            loc = (
                "Pasal "
                + group["first"]
                + ("–" + group["last"] if group["last"] != group["first"] else "")
            )
            rows.append(
                dict(
                    group="web",
                    title=doc["title"],
                    url=doc["source"] + "#page=" + str(group["page"]),
                    locator=loc,
                    excerpt=group["excerpt"],
                    published_at=doc["issued"],
                    basis=doc["scope"],
                    chapter_index={
                        str(n): dict(name=name, terms=terms)
                        for start, end, name, terms in doc.get("chapters", [])
                        for n in range(
                            max(start, int(group["first"])),
                            min(end, int(group["last"])) + 1,
                        )
                    },
                    subjects={
                        k: v
                        for k, v in doc.get("subjects", {}).items()
                        if int(group["first"]) <= int(k) <= int(group["last"])
                    },
                    primary=True,
                )
            )
    return rows


def guide(sources):
    """Build a citation index from the actual clauses, including legal time units."""
    index = []
    for s in sources:
        if not s.get("primary") or s.get("decision"):
            continue
        for number, body in re.findall(r"(?:^|\n)Pasal (\d+) (.*)", s["excerpt"]):
            terms = s.get("subjects", {}).get(number, [])
            if not terms:
                continue
            index.append(
                dict(
                    article=number,
                    chapter=s.get("chapter_index", {}).get(number, {}).get("name", ""),
                    ref=s["id"],
                    subjects=terms,
                    periods=re.findall(
                        r"paling (?:lama|lambat) (\d+) \([^)]+\) Hari", body
                    ),
                    forms=list(
                        dict.fromkeys(re.findall(r"Formulir Model (\w+\.\d+)", body))
                    ),
                )
            )
        definition = re.search(r"\bHari adalah [^.]+\.", s["excerpt"])
        if definition:
            index.append(
                dict(
                    ref=s["id"],
                    locator=s["locator"].split("–")[0],
                    definition=definition[0],
                )
            )
    return index


def constraints(index, blocks):
    """Check explicitly cited statutory time periods against the source, not a fixed answer."""
    all_text = " ".join(b["text"] for b in blocks)
    issues = []
    if (
        any("hari kerja" in e.get("definition", "") for e in index)
        and re.search(r"\d+ (hari|days?)\b", all_text, re.I)
        and not re.search(r"hari kerja|working days?|business days?", all_text, re.I)
    ):
        issues.append(
            "Use the defined statutory time unit in the answer (including translations)."
        )
    for e in index:
        if "registrasi" in e.get("subjects", []) and re.search(
            r"registr|register", all_text, re.I
        ):
            if not re.search(r"\b" + e["article"] + r"\b", all_text):
                issues.append(
                    f"Cite the registration rule itself in prose (article {e['article']}) and include {e['ref']} in refs."
                )
        if len(e.get("periods", [])) < 2:
            continue
        if e["ref"] not in {v for b in blocks for v in b["refs"]}:
            continue
        values = set(
            re.findall(
                r"\b(\d+)\s+(?:working |business )?(?:hari|days?)\b", all_text, re.I
            )
        )
        periods = set(e["periods"])
        if periods & values and not all(
            re.search(r"\b" + v + r"\b", all_text) for v in periods
        ):
            issues.append(
                f"Check all {e['periods']} time limits and triggers in article {e['article']}, including conditional provisions."
            )
    return issues


def procedural_scope(sources, questions):
    """Resolve shared decision terminology in the procedure the user named.

    A regulation may use the same term in unrelated chapters. Only narrow
    explicit stage comparisons within one instrument. Leave other queries
    and requests for additional evidence unchanged.
    """
    if not questions or any(s.get("group") != "web" for s in sources):
        return None
    q = " ".join(questions[-3:]).casefold()
    if not re.search(r"perbedaan|banding|distinction|difference|compar", q):
        return None
    if re.search(r"amend|terbaru|latest|current|perubahan|koreksi|correction", q):
        return None
    selected = []
    chapters = set()
    decisions = []
    for s in sources:
        if not s.get("primary") or s.get("decision"):
            continue
        passages = []
        for line in s["excerpt"].splitlines():
            if re.search(r"\bHari adalah [^.]+\.", line):
                passages.append(line)
                continue
            heading = re.match(r"Pasal (\d+) ", line)
            if not heading:
                continue
            n = heading[1]
            row = s.get("chapter_index", {}).get(n)
            if not row or not any(
                re.search(r"\b" + re.escape(k) + r"\b", q) for k in row["terms"]
            ):
                continue
            if n not in s["subjects"]:
                continue
            passages.append(line)
            if any(
                phrase in q for phrase in s["subjects"][n] if len(phrase.split()) > 1
            ):
                if re.search(r"\b(?:rapat pleno|hearing|plenary)\b", line, re.I):
                    chapters.add(row["name"])
                    decisions.append(n)
        if passages:
            selected.append(dict(s, excerpt="\n".join(passages)))
    if len(chapters) < 2 or not selected:
        return None
    return selected, decisions


def timed_activities(sources):
    """Preserve the grammatical subject and trigger in operative time clauses."""
    clauses = []
    for row in sources:
        if not row.get("primary") or row.get("decision"):
            continue
        for n, body in re.findall(r"(?m)^Pasal (\d+) (.+)", row["excerpt"]):
            for sentence in re.split(r"(?<=\.) (?=\(\d+\))", body):
                match = re.search(
                    r"paling (?:lama|lambat) \d+ \([^)]+\) Hari", sentence
                )
                if match:
                    clauses.append(
                        dict(
                            article=n,
                            ref=row["id"],
                            activity=sentence[: match.start()].strip(),
                            limit=match[0],
                            trigger=sentence[match.end() :].split(".")[0].strip(),
                        )
                    )
    return clauses
