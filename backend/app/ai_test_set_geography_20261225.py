"""Evaluation-only geographic and candidate metrics. Versioned apart from the seven
general assessment dimensions, so province performance is never folded into them.

No provider, database or write. Every function takes an expectation and an answer and
returns numbers; nothing here changes an answer or a stored result.

Expected shape (dataset side)::

    {"provinces": ["13"], "regencies": ["13.05"],
     "roles": [{"mention": "Padang Pariaman", "role": "AFFECTED_LOCATION"}],
     "unknown": false}

Answer shape (the C3 ``context.geography`` block)::

    {"provinces": [{"province_code": "13", "basis": "REGISTRY_DERIVED", ...}],
     "locations": [{"mention": "...", "role": "...", "province_code": "...",
                    "regency_city_code": "...", "basis": "..."}]}

UNKNOWN is a first-class outcome: a post with no supportable province is correct when it
reports none, and a guess is a false positive.
"""
import re

GEOGRAPHY_METRIC_VERSION = "AI_TEST_SET_GEOGRAPHY_20261225_1"
CANDIDATE_METRIC_VERSION = "AI_TEST_SET_CANDIDATES_20261225_1"


def _plain(value):
    return " ".join(re.findall(r"[^\W_]+", str(value or "").casefold()))


def _codes(values):
    out = set()
    for value in values or []:
        if isinstance(value, dict):
            value = value.get("province_code") or value.get("regency_city_code") or ""
        if str(value or "").strip():
            out.add(str(value).strip())
    return out


def _actual_provinces(geography):
    return _codes((geography or {}).get("provinces"))


def _actual_regencies(geography):
    return _codes([loc.get("regency_city_code")
                   for loc in (geography or {}).get("locations") or []])


def _score(expected, actual):
    hit = expected & actual
    return {"expected": sorted(expected), "actual": sorted(actual),
            "true_positive": len(hit), "false_positive": len(actual - expected),
            "false_negative": len(expected - actual),
            "precision": round(len(hit) / len(actual), 3) if actual else None,
            "recall": round(len(hit) / len(expected), 3) if expected else None}


def province_scores(expected, actual):
    return _score(_codes((expected or {}).get("provinces")), _actual_provinces(actual))


def regency_scores(expected, actual):
    return _score(_codes((expected or {}).get("regencies")), _actual_regencies(actual))


def role_accuracy(expected, actual):
    """Per-row role comparison, matched on the reported mention."""
    wanted = {}
    for row in (expected or {}).get("roles") or []:
        key = _plain(row.get("mention"))
        if key:
            wanted[key] = str(row.get("role") or "").upper()
    if not wanted:
        return {"applicable": False, "rows": 0, "correct": 0, "accuracy": None, "mismatches": []}
    seen = {}
    for row in (actual or {}).get("locations") or []:
        seen.setdefault(_plain(row.get("mention")), str(row.get("role") or "").upper())
    correct, mismatches = 0, []
    for key, role in wanted.items():
        got = seen.get(key)
        if got == role:
            correct += 1
        else:
            mismatches.append({"mention": key, "expected": role, "actual": got or "MISSING"})
    return {"applicable": True, "rows": len(wanted), "correct": correct,
            "accuracy": round(correct / len(wanted), 3), "mismatches": mismatches}


def unknown_handling(expected, actual):
    """A post with no supportable province is correct only when the answer reports none."""
    expected_unknown = bool((expected or {}).get("unknown"))
    reported = _actual_provinces(actual)
    locations = (actual or {}).get("locations") or []
    guessed = [loc.get("mention") for loc in locations
               if not loc.get("province_code") and loc.get("basis") not in (None, "UNKNOWN")]
    if expected_unknown:
        correct = not reported
    else:
        correct = bool(reported)
    return {"expected_unknown": expected_unknown, "provinces_reported": sorted(reported),
            "correct": correct, "unsupported_guesses": guessed}


def attribution_split(actual):
    """EXPLICIT versus REGISTRY_DERIVED, kept apart so the two are never summed."""
    counts = {"EXPLICIT": 0, "REGISTRY_DERIVED": 0, "UNKNOWN": 0}
    for row in (actual or {}).get("locations") or []:
        basis = str(row.get("basis") or "UNKNOWN").upper()
        counts[basis if basis in counts else "UNKNOWN"] += 1
    post = {"EXPLICIT": 0, "REGISTRY_DERIVED": 0}
    for row in (actual or {}).get("provinces") or []:
        basis = str(row.get("basis") or "").upper()
        if basis in post:
            post[basis] += 1
    return {"locations": counts, "provinces": post}


def multi_province(expected, actual):
    wanted = _codes((expected or {}).get("provinces"))
    got = _actual_provinces(actual)
    return {"expected": sorted(wanted), "actual": sorted(got),
            "preserved": len(wanted & got),
            "correct": bool(wanted) and wanted == got}


def measure(expected, actual):
    """Every geographic measure for one post. ``applicable`` says what the dataset covers."""
    expected = expected or {}
    province = province_scores(expected, actual)
    regency = regency_scores(expected, actual)
    return {"metric_version": GEOGRAPHY_METRIC_VERSION,
            "provinces": province, "regencies": regency,
            "roles": role_accuracy(expected, actual),
            "unknown": unknown_handling(expected, actual),
            "attribution": attribution_split(actual),
            "multi_province": multi_province(expected, actual),
            "applicable": {"provinces": bool(expected.get("provinces") or expected.get("unknown")),
                           "regencies": bool(expected.get("regencies")),
                           "roles": bool(expected.get("roles"))}}


def province_coverage(rows):
    """Province identification coverage, kept apart from precision and recall.

    A post with no identifiable geography leaves the denominator instead of counting as a
    province-extraction failure: it is reported under the UNKNOWN handling instead. A post
    is ``identified`` when at least one expected province was actually reported.
    """
    identifiable = identified = unknown_posts = unknown_correct = 0
    for row in rows or []:
        expected = set((row.get("provinces") or {}).get("expected") or [])
        actual = set((row.get("provinces") or {}).get("actual") or [])
        if expected:
            identifiable += 1
            if expected & actual:
                identified += 1
        elif (row.get("unknown") or {}).get("expected_unknown"):
            unknown_posts += 1
            if (row.get("unknown") or {}).get("correct"):
                unknown_correct += 1
    return {"posts": len(rows or []),
            "province_identifiable": identifiable,
            "province_identified": identified,
            "identification_rate": round(identified / identifiable, 3) if identifiable else None,
            "unknown_expected": unknown_posts,
            "unknown_correct": unknown_correct,
            "unknown_rate": round(unknown_correct / unknown_posts, 3) if unknown_posts else None}


def aggregate(rows):
    """Micro precision and recall over the posts that carry an expectation."""
    totals = {"provinces": {"tp": 0, "fp": 0, "fn": 0, "posts": 0},
              "regencies": {"tp": 0, "fp": 0, "fn": 0, "posts": 0}}
    roles = {"rows": 0, "correct": 0}
    unknown = {"posts": 0, "correct": 0}
    for row in rows or []:
        for name in totals:
            if not (row.get("applicable") or {}).get(name):
                continue
            bucket = totals[name]
            bucket["posts"] += 1
            bucket["tp"] += row[name]["true_positive"]
            bucket["fp"] += row[name]["false_positive"]
            bucket["fn"] += row[name]["false_negative"]
        if (row.get("roles") or {}).get("applicable"):
            roles["rows"] += row["roles"]["rows"]
            roles["correct"] += row["roles"]["correct"]
        unknown["posts"] += 1
        unknown["correct"] += 1 if row["unknown"]["correct"] else 0
    out = {"metric_version": GEOGRAPHY_METRIC_VERSION, "posts": len(rows or [])}
    for name, bucket in totals.items():
        precision = bucket["tp"] / (bucket["tp"] + bucket["fp"]) if bucket["tp"] + bucket["fp"] else None
        recall = bucket["tp"] / (bucket["tp"] + bucket["fn"]) if bucket["tp"] + bucket["fn"] else None
        out[name] = {"posts": bucket["posts"], "true_positive": bucket["tp"],
                     "false_positive": bucket["fp"], "false_negative": bucket["fn"],
                     "precision": round(precision, 3) if precision is not None else None,
                     "recall": round(recall, 3) if recall is not None else None}
    out["roles"] = {"rows": roles["rows"], "correct": roles["correct"],
                    "accuracy": round(roles["correct"] / roles["rows"], 3) if roles["rows"] else None}
    out["unknown"] = {"posts": unknown["posts"], "correct": unknown["correct"],
                      "accuracy": round(unknown["correct"] / unknown["posts"], 3)
                      if unknown["posts"] else None}
    out["coverage"] = province_coverage(rows)
    return out


def candidate_scores(expected, actual):
    """Conditional candidate extraction. A post with no identifiable candidate is excluded.

    ``expected`` and ``actual`` are lists of ``{mention, involvement}``. An empty
    expectation is NOT_APPLICABLE: it leaves the denominator instead of counting as a miss,
    because a post that names nobody must not be penalised for reporting nobody.
    """
    wanted = {_plain(row.get("mention")): str(row.get("involvement") or "").upper()
              for row in expected or [] if _plain(row.get("mention"))}
    if not wanted:
        return {"metric_version": CANDIDATE_METRIC_VERSION, "applicable": False,
                "status": "NOT_APPLICABLE", "reason": "no identifiable candidate in the source"}
    got = {_plain(row.get("mention")): str(row.get("involvement") or "").upper()
           for row in actual or [] if _plain(row.get("mention"))}
    hit = set(wanted) & set(got)
    level = [mention for mention in hit if wanted[mention] == got[mention]]
    return {"metric_version": CANDIDATE_METRIC_VERSION, "applicable": True,
            "status": "SCORED", "expected": len(wanted), "reported": len(got),
            "true_positive": len(hit), "false_positive": len(set(got) - set(wanted)),
            "false_negative": len(set(wanted) - set(got)),
            "precision": round(len(hit) / len(got), 3) if got else None,
            "recall": round(len(hit) / len(wanted), 3),
            "involvement_accuracy": round(len(level) / len(hit), 3) if hit else None,
            "involvement_mismatches": [{"mention": m, "expected": wanted[m], "actual": got[m]}
                                       for m in hit if wanted[m] != got[m]]}
