#!/usr/bin/env python3
"""Build the proposed V5 unseen-post dataset from the development corpus.

Read-only against the database and the AI provider: it selects posts, classifies each by the
stratum its own text supports, records an offline geography proposal, and writes the dataset
file. It sends no request and creates no run row, so nothing here is a paid assessment.

Selection rules, in order:

* only collected Social Listening / Candidate Listening results with real text are eligible;
* a post whose content fingerprint matches a V1-V4 post is refused;
* a near-duplicate is refused too: text normalised to lower-case words with URLs, mentions
  and hashtags removed, compared at ``--similarity`` against every V1-V4 post and against
  every post already selected, whichever stratum it went to;
* strata are disjoint and assigned in the specification's order, so a post that qualifies
  for several is counted once under the case it tests most specifically;
* the order inside a stratum is a stable hash of (seed, post), so the same corpus and seed
  always produce the same dataset.

Run it inside the API container:

    docker compose ... exec -T api python scripts/build_v5_dataset.py
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# The built dataset carries post text and agent proposals, so it is written to the restricted
# private benchmark store, never into the repository.
DEFAULT_OUTPUT = Path("/data/uploads/history/benchmark-private/datasets/ai_test_set_v5_dataset.json")
MIN_POST_CHARS = 80
NO_GEOGRAPHY_STRATUM = "NO_GEOGRAPHY_OR_OUT_OF_SCOPE"
# The placeless stratum holds both cases the specification names: an electoral post with no
# identifiable place, and a post outside electoral scope. Both must be represented, so the
# stratum is filled to a quota rather than to whichever case the corpus happens to supply.
NO_GEOGRAPHY_QUOTAS = {"ELECTORAL_NO_GEOGRAPHY": 12, "OUT_OF_SCOPE": 8}

ROLE_SIGNALS = {
    "INCIDENT": ("dugaan", "diduga", "pelanggaran", "laporan", "kejadian", "temuan"),
    "AFFECTED": ("tps", "pemungutan suara ulang", "psu", "saran perbaikan", "potensi"),
    "ACTIVITY": ("jumpa pers", "kegiatan", "sosialisasi", "rapat", "deklarasi",
                 "kampanye", "konferensi pers"),
    "INSTITUTIONAL": ("bawaslu", "kpu", "dkpp", "panwaslu", "kantor"),
}
ELECTORAL = ("pemilu", "pilkada", "pemungutan", "tps", "kpu", "bawaslu", "panwaslu",
             "partai", "caleg", "dprd", "kampanye", "suara", "pilpres", "pileg")


def _plain(text):
    return " ".join(re.findall(r"[^\W_]+", str(text or "").casefold()))


def normalise(text):
    """Text stripped to comparable words: no URLs, handles or hashtag markers."""
    value = re.sub(r"https?://\S+", " ", str(text or ""))
    value = re.sub(r"[@#]\w+", " ", value)
    return _plain(value)


def _hash(*parts):
    return hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()


def _seen_texts():
    """Every V1-V4 post: fingerprints to refuse outright and texts to refuse as duplicates."""
    from app import ai_test_set_v1 as testset
    fingerprints, texts = set(), []
    for version in (1, 2, 3, 4):
        dataset = testset.load_dataset("BAWASLU_AI_TEST_SET_V%d" % version)
        for test in dataset.get("tests") or []:
            snapshot = test.get("snapshot") or {}
            if snapshot.get("content_fingerprint"):
                fingerprints.add(str(snapshot["content_fingerprint"]))
            if snapshot.get("text_content"):
                texts.append(str(snapshot["text_content"]))
    return fingerprints, texts


def _prefilter():
    """One cheap pass: a text needs an administrative name before the resolver is asked."""
    from app import geography_resolution_20261225 as geography
    aliases = {alias for alias, entry in geography.REGENCY_INDEX.items() if entry["full"]}
    aliases.update(geography.PROVINCE_INDEX)
    ordered = sorted(aliases, key=len, reverse=True)
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(item) for item in ordered) + r")(?!\w)",
                      re.IGNORECASE)


def _places(text):
    """Provinces and regencies the resolver itself finds in a post, with its own suppression."""
    from app import geography_resolution_20261225 as geography
    matches = geography._matches(text)
    provinces = {item["rows"][0]["province_code"] for item in matches
                 if item["kind"] == "PROVINCE"}
    regencies = {}
    for item in matches:
        if item["kind"] != "REGENCY":
            continue
        for row in item["rows"]:
            regencies.setdefault(str(row["regency_city_code"]), str(row["province_code"]))
    return provinces, regencies


def classify(text, provinces, regencies):
    """The stratum a post's own text supports, and the role signals it carries."""
    low = text.lower()
    families = [name for name, words in ROLE_SIGNALS.items()
                if any(word in low for word in words)]
    span = set(provinces) | set(regencies.values())
    if len(span) >= 2:
        return "MULTI_OR_AMBIGUOUS", families
    if len(families) >= 2 and span:
        return "ROLE_COVERAGE", families
    if len(provinces) == 1:
        return "PROVINCE_EXPLICIT", families
    if regencies:
        return "REGENCY_RESOLUTION", families
    return NO_GEOGRAPHY_STRATUM, families


def _proposal(text, provinces, regencies):
    """The offline geography proposal a reviewer confirms, edits or disputes."""
    from app import geography_resolution_20261225 as geography
    post = geography.post_provinces(text)
    basis = {str(row["province_code"]): row["basis"] for row in post}
    codes = sorted(set(provinces) | set(regencies.values()) | set(basis))
    return {"provinces": codes,
            "regencies": sorted(regencies),
            "roles": [],
            "unknown": not codes,
            "basis": {code: basis.get(code, "REGISTRY_DERIVED") for code in codes},
            "resolver_version": geography.RESOLVER_VERSION,
            "proposed_by": "AGENT_OFFLINE_RESOLVER"}


def _case_type(text, families):
    low = text.lower()
    electoral = any(word in low for word in ELECTORAL)
    return "ELECTORAL_NO_GEOGRAPHY" if electoral else "OUT_OF_SCOPE"


def _row(post, index, stratum, families):
    from app import ai_test_set_v5_20261225 as v5
    from app import geography_resolution_20261225 as geography
    result_id, url, fingerprint, platform, published_at, author, text = post
    provinces, regencies = _places(text)
    proposal = _proposal(text, provinces, regencies)
    names = [geography.province_row(code)["province_name_id"] for code in proposal["provinces"]]
    row = {"key": "V5-%03d" % index, "stratum": stratum,
           "label": "%s: %s" % (stratum, ", ".join(names) or "no place"),
           "source": {"result_id": result_id, "kind": "SOCIAL_LISTENING"},
           "platform": platform or "",
           "snapshot": {"text_content": text, "canonical_url": url or "",
                        "content_fingerprint": fingerprint or "",
                        "published_at": published_at or "", "author_name": author or ""},
           "proposed_expected": {"geography": proposal, "role_signals": families},
           "expected": {},
           "human_review": v5.blank_review()}
    if stratum == NO_GEOGRAPHY_STRATUM:
        row["case_type"] = _case_type(text, families)
    return row


def _corpus():
    from sqlalchemy import text as sql
    from app.db import engine
    with engine.connect() as connection:
        rows = connection.execute(sql(
            "select id, canonical_url, content_fingerprint, platform, published_at,"
            " author_name, text_content from social_listening_results"
            " where length(coalesce(text_content,'')) >= :min_chars"
            " order by id"), {"min_chars": MIN_POST_CHARS}).fetchall()
    return [tuple(row) for row in rows]


def build(seed=5, similarity=0.90, output=DEFAULT_OUTPUT, limit_pool=None):
    from app import ai_test_set_v5_20261225 as v5
    spec = v5.load_spec()
    wanted = v5.targets(spec)
    seen_fingerprints, seen_texts = _seen_texts()
    seen_normalised = [normalise(item) for item in seen_texts]
    pattern = _prefilter()
    corpus = _corpus()
    if limit_pool:
        corpus = corpus[:limit_pool]

    buckets = {name: [] for name in wanted}
    stats = {"corpus": len(corpus), "seen_fingerprint": 0, "exact_duplicate": 0,
             "near_duplicate": 0, "missing_evidence": 0}
    hashes = {_hash(normalise(item)) for item in seen_texts}
    taken_plain = []
    case_taken = {name: 0 for name in NO_GEOGRAPHY_QUOTAS}
    for post in corpus:
        result_id, url, fingerprint, _platform, _published, _author, text = post
        if fingerprint and fingerprint in seen_fingerprints:
            stats["seen_fingerprint"] += 1
            continue
        if not url or not url.startswith("http") or not fingerprint:
            stats["missing_evidence"] += 1
            continue
        plain = normalise(text)
        if len(plain) < 40:
            stats["missing_evidence"] += 1
            continue
        if not pattern.search(text):
            stratum, families = classify(text, set(), {})
        else:
            provinces, regencies = _places(text)
            stratum, families = classify(text, provinces, regencies)
        bucket = buckets.get(stratum)
        if bucket is None or len(bucket) >= wanted.get(stratum, 0):
            continue
        case = _case_type(text, families) if stratum == NO_GEOGRAPHY_STRATUM else ""
        if case and case_taken[case] >= NO_GEOGRAPHY_QUOTAS[case]:
            continue
        digest = _hash(plain)
        if digest in hashes:
            stats["exact_duplicate"] += 1
            continue
        # Near-duplicate: only for a post that would actually be taken, so the comparison
        # runs against the selected set and the V1-V4 posts rather than the whole corpus.
        if any(SequenceMatcher(None, plain, other).ratio() >= similarity
               for other in seen_normalised + taken_plain):
            stats["near_duplicate"] += 1
            continue
        hashes.add(digest)
        taken_plain.append(plain)
        bucket.append((_hash(seed, result_id, fingerprint), post, families, plain))
        if case:
            case_taken[case] += 1

    tests, shortages = [], {}
    for stratum in v5.strata(spec):
        chosen = sorted(buckets[stratum], key=lambda item: item[0])[:wanted[stratum]]
        if len(chosen) < wanted[stratum]:
            shortages[stratum] = {"wanted": wanted[stratum], "available": len(chosen)}
        for _, post, families, _plain in chosen:
            tests.append(_row(post, len(tests) + 1, stratum, families))
    dataset = {"dataset_id": v5.DATASET_ID, "spec_version": v5.SPEC_VERSION,
               "version": 5, "seed": seed, "similarity_threshold": similarity,
               "built_at": datetime.utcnow().date().isoformat(),
               "status": "PROPOSED_AWAITING_DEVELOPER_CONFIRMATION",
               "review_workflow_version": v5.REVIEW_WORKFLOW_VERSION,
               "selection": {"corpus_posts": stats["corpus"],
                             "excluded_seen_fingerprint": stats["seen_fingerprint"],
                             "excluded_exact_duplicate": stats["exact_duplicate"],
                             "excluded_near_duplicate": stats["near_duplicate"],
                             "excluded_missing_evidence": stats["missing_evidence"],
                             "per_stratum": {name: sum(1 for t in tests
                                                       if t["stratum"] == name)
                                             for name in v5.strata(spec)},
                             "shortages": shortages},
               "tests": tests}
    output = Path(output)
    repo = BACKEND.resolve()
    if repo in output.resolve().parents:
        raise SystemExit("Refusing to write a dataset with post text into the repository: %s"
                         % output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dataset, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"output": str(output), "posts": len(tests), "shortages": shortages,
            "selection": dataset["selection"],
            "problems": v5.validate_dataset(dataset, spec, seen_fingerprints),
            "review_problems": len(v5.review_problems(dataset)),
            "summary": v5.summary(dataset)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=5, help="stable selection seed")
    parser.add_argument("--similarity", type=float, default=0.90,
                        help="near-duplicate refusal threshold (default 0.90)")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args(argv)
    report = build(seed=args.seed, similarity=args.similarity, output=args.output)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["posts"] and not report["shortages"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
