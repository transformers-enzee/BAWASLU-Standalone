"""Read-only coverage projection using the existing Electoral Issue Topic keys.

Counts are campaign/source evidence records, not cases or confirmed violations.
The denominator is the full authorized briefing snapshot, never the bounded
provider input or the union of other generated cards.
"""


def issue_topics(record, selected_topic=""):
    keys = {key for key in (record.get("topics") or [])
            if isinstance(key, str) and key}
    basis = record.get("correction_basis")
    if isinstance(basis, str) and basis:
        keys.add(basis)
    return keys & {selected_topic} if selected_topic else keys


def expected_issue_topic_coverages(evidence, cards, selected_topic=""):
    """Return aligned projections for priority cards only, without new AI calls."""
    by_topic = {}
    topics_by_id = {}
    for key, record in evidence.items():
        topics = issue_topics(record, selected_topic)
        topics_by_id[key] = topics
        for topic in topics:
            by_topic.setdefault(topic, set()).add(key)

    projections = []
    for card in cards:
        linked = set(card.get("evidence_ids") or []) & evidence.keys()
        targets = set().union(*(topics_by_id[key] for key in linked))
        rows = []
        population = set()
        classified = set()
        for topic in targets:
            cohort = by_topic[topic]
            cited = linked & cohort
            population.update(cohort)
            classified.update(cited)
            rows.append({"key": topic, "records": len(cited),
                         "expected": len(cited), "total": len(cohort),
                         "remaining": len(cohort - cited)})
        rows.sort(key=lambda row: (-row["expected"], row["key"]))
        projections.append({
            "records": len(linked), "classified": len(classified),
            "topicCount": len(rows), "expected": len(classified),
            "total": len(population) if targets else None,
            "remaining": len(population - classified) if targets else None,
            "overlap": (sum(row["expected"] for row in rows) > len(classified)
                        or sum(row["total"] for row in rows) > len(population)),
            "rows": rows,
        })
    return projections
