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
                    primary=True,
                )
            )
    return rows
