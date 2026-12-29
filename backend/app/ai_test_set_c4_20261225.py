"""C4 test-set routing: calibration-only dataset, loaded-configuration guard and cache identity.

The operational AI Assessment engine, the C1/C2 layer and the C3 layer are untouched: a
caller that wants any of them keeps calling its own module. This module routes the C4 pair
that lives in :mod:`assessment_context_c4_20261225` and
:mod:`assessment_layer1_c4_20261225`, and it only ever runs the **calibration** posts of
the V5 dataset - the 120-post holdout is refused by name and never exposed.

    wire contract      PHASE1_CONTEXT_20261225_C4
    contract           LAYER1_20261225_COMPACT_5
    prompt             LAYER1_PROMPT_20261225_10
    resolver           BAWASLU_GEO_RESOLVER_20261225_1
    anchor vocabulary  C4_EVENT_ANCHOR_20261225_1

Three things this module owns:

* **A loaded-configuration guard.** :func:`preflight` reads back what a request would
  actually send - the prompt markers, the contract enum, the strict schema, the
  ``anchor_class`` enum, the resolver version - and compares them with the cache identity
  the answer would be stored under. :func:`require_loaded_configuration` raises before a
  single request when they differ, so the Group A defect (a run recorded under one pair
  while the request, the schema and the validator used another) cannot reach a provider.
* **A cache identity of its own.** :func:`cache_key` mixes the wire contract, the anchor
  vocabulary, the resolver and the answer's source into the key, so a C4 answer can never
  collide with a C1/C2/C3 answer, and an offline fixture answer can never be reused as a
  paid provider answer.
* **Persistence and reporting.** :func:`run` writes the same ``AITestSetRun`` row the other
  rounds write, under a C4 dataset id, and reports the anchor the model wrote beside the
  anchor that survived validation - including the anchors the deterministic checks refused
  and the unsupported excerpts that survived, so a false rejection is visible as such and
  is never scored as a model win.

An offline round takes an injected sender and records **zero** provider requests; its
report is marked ``OFFLINE_FIXTURE_NOT_ACCURACY_EVIDENCE``. A provider round needs a frozen
two-reviewer ground truth and a confirmed expectation for every chosen post. Nothing here
sends a request on its own.
"""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from time import monotonic

from . import ai_provider_config
from . import ai_test_set_v1 as testset
from . import ai_test_set_v5_20261225 as v5
from . import assessment_layer1_c4_20261225 as c4
from .assessment_candidate_involvement_20261229 import registry_snapshot

SWITCH = "BAWASLU_LAYER1_CONTEXT_CONTRACT"
MODE = "C4"
DATASET_ID = "BAWASLU_AI_TEST_SET_V5_C4"
OFFLINE_DATASET_ID = "BAWASLU_AI_TEST_SET_V5_C4_OFFLINE"
DATASET_PATH = Path(__file__).with_name("ai_test_set_v5_dataset.json")
CACHE_IDENTITY_VERSION = "AI_TEST_SET_C4_CACHE_20261228_4"
SOURCES = ("PROVIDER", "OFFLINE_FIXTURE")
OFFLINE_EVIDENCE = "OFFLINE_FIXTURE_NOT_ACCURACY_EVIDENCE"
PROVIDER_EVIDENCE = "PROVIDER_REQUEST"

# The checks that rewrite a row rather than refuse it. Reported apart from a rejection so a
# demotion is never read as a dropped fact.
DEMOTION_CODES = ("C4_STATEMENT_DATE_AS_INCIDENT", "C4_HEARING_DATE_AS_INCIDENT",
                  "C4_GENERIC_REFERENCE_DATE", "C4_PROPOSED_ACTION_INCIDENT_DATE",
                  "C4_PROPOSED_ACTION_INCIDENT_LOCATION", "C4_PROVINCE_UNSUPPORTED")
REJECTION_CODES = ("C4_ANCHOR_REJECTED", "C4_LOCATION_REJECTED", "C4_ACTIVITY_REJECTED",
                   "C4_DATE_REJECTED", "C4_CLUE_REJECTED", "C4_CONTEXT_REJECTED_OUT_OF_SCOPE")


class LoadedConfigurationError(RuntimeError):
    """The objects a request would use are not the frozen C4 pair, so nothing is sent."""


def enabled():
    """Routing switch: ``BAWASLU_LAYER1_CONTEXT_CONTRACT=C4`` selects this module."""
    return os.getenv(SWITCH, "").strip().upper() == MODE


def load_dataset(path=None):
    """The V5 dataset a run may use. Read-only: a run never writes to it.

    The tracked file is a manifest without post text or labels, so the default hydrates it from
    the restricted private benchmark store and raises
    :class:`app.benchmark_private_20261229.PrivateBenchmarkUnavailable` when the store is not
    available. A path is a caller's own copy.
    """
    if path is not None:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    from . import benchmark_private_20261229 as store

    return store.load_dataset("BAWASLU_AI_TEST_SET_V5")


def cache_identity():
    """The identity a C4 answer is cached under, read from the loaded objects."""
    ids = c4.identifiers()
    return {"version": CACHE_IDENTITY_VERSION, "contract": ids["contract"],
            "prompt_version": ids["prompt_version"], "wire_contract": ids["wire_contract"],
            "anchor_vocabulary": ids["anchor_vocabulary"], "resolver": ids["resolver"],
            "aliases": ids["aliases"], "anchor_checks": ids["anchor_checks"],
            "date_checks": ids["date_checks"], "geo_checks": ids["geo_checks"]}


def cache_key(test, model, source="PROVIDER"):
    """Identity of one C4 assessment: source, loaded versions, model and post text.

    The source is part of the key, so a fixture answer and a provider answer are never the
    same cache entry even when the post and the versions are identical.
    """
    if source not in SOURCES:
        raise ValueError("source must be one of %s" % ", ".join(SOURCES))
    material = json.dumps({"dataset": DATASET_ID, "source": source, "model": model,
                           "text": (test.get("snapshot") or {}).get("text_content"),
                           **cache_identity()}, sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]


def preflight():
    """What a C4 request would send, and every way the loaded objects are not the C4 pair.

    ``c4.preflight()`` already reads the schema enums, the anchor vocabulary, the date
    kinds, the resolver and the prompt markers from the live objects. This adds the cache
    identity: it must name the same versions the request reports, and it must not collide
    with a C1/C2/C3 key for the same post.
    """
    report = c4.preflight()
    loaded = dict(report["loaded"])
    problems = list(report["problems"])
    identity = cache_identity()
    loaded["cache_identity"] = identity
    for field in ("contract", "prompt_version", "wire_contract", "resolver", "anchor_checks",
                  "date_checks", "geo_checks"):
        if identity[field] != loaded.get(field):
            problems.append("cache identity %s %s differs from the request's %s"
                            % (field, identity[field], loaded.get(field)))
    probe = {"snapshot": {"text_content": "preflight probe"}}
    keys = {"c4_provider": cache_key(probe, "model"),
            "c4_offline": cache_key(probe, "model", "OFFLINE_FIXTURE"),
            "c1": testset._cache_key(probe, "model", testset.CONTRACT, testset.PROMPT_VERSION)}
    from . import assessment_layer1_c3_20261225 as c3_layer
    keys["c3"] = testset._cache_key(probe, "model", c3_layer.CONTRACT, c3_layer.PROMPT_VERSION)
    loaded["cache_keys"] = keys
    if len(set(keys.values())) != len(keys):
        problems.append("cache identity collides across C1/C3/C4 or across the answer source")
    return {"loaded": loaded, "problems": problems}


def require_loaded_configuration():
    """The loaded C4 identity, or an exception naming every mismatch. Never sends."""
    report = preflight()
    if report["problems"]:
        raise LoadedConfigurationError(
            "The loaded configuration is not the frozen C4 pair: "
            + "; ".join(report["problems"]))
    return report["loaded"]


def selection(dataset, keys=None):
    """The posts a C4 round may run: calibration only. A holdout post is refused by name."""
    split = v5.split(dataset)
    calibration = list(split["calibration"])
    holdout = set(split["holdout"])
    known = {str(test.get("key")) for test in dataset.get("tests") or []}
    wanted = calibration if keys is None else [str(key) for key in keys]
    return {"calibration": calibration, "holdout": sorted(holdout),
            "calibration_size": split["calibration_size"],
            "holdout_size": split["holdout_size"], "preserved": split["preserved"],
            "chosen": [key for key in wanted if key not in holdout and key in known],
            "refused_holdout": [key for key in wanted if key in holdout],
            "unknown": [key for key in wanted if key not in known and key not in holdout]}


def adapt(test):
    """A V5 post in the shape the shared comparison helpers read."""
    snapshot = test.get("snapshot") or {}
    return {"key": test.get("key"),
            "scenario": test.get("label") or test.get("stratum") or "",
            "result_id": (test.get("source") or {}).get("result_id"),
            "stratum": test.get("stratum"), "snapshot": snapshot,
            "proposed_expected": test.get("proposed_expected") or {},
            "expected": test.get("expected") or {}}


def anchor_report(result, raw=None, diagnostics=None):
    """The anchor the answer wrote, the anchor that survived, and what the checks did.

    A rejected anchor is reported under ``rejected`` as a *candidate false rejection*: the
    deterministic checks are guards against known failures, not an understanding of the
    sentence, so a human reads every rejection before it is called wrong. The demotions are
    listed apart because a demoted row was kept, not dropped.
    """
    context = (result or {}).get("context") or {}
    raw_context = (raw or {}).get("context") if isinstance(raw, dict) else None
    raw_anchor = (raw_context or {}).get("event_anchor")
    raw_anchor = raw_anchor if isinstance(raw_anchor, dict) else None
    anchor = context.get("event_anchor") if isinstance(context.get("event_anchor"), dict) else None
    codes = [str(row.get("code") or "") for row in diagnostics or []]
    return {
        "raw": None if raw_anchor is None else {
            "value": raw_anchor.get("value"), "quote": raw_anchor.get("quote"),
            "anchor_class": raw_anchor.get("anchor_class"),
            "reported_via": raw_anchor.get("reported_via"),
            "anchor_status": (raw_context or {}).get("anchor_status")},
        "validated": {"value": (anchor or {}).get("value"),
                      "anchor_class": (anchor or {}).get("anchor_class"),
                      "anchor_status": context.get("anchor_status")},
        "checks": context.get("anchor_checks") or [],
        "rejected": [row for row in context.get("rejected_unsupported") or []
                     if str(row.get("field")) == "event_anchor"],
        "demotions": [code for code in codes if code in DEMOTION_CODES],
        "rejections": [code for code in codes if code in REJECTION_CODES],
        # Accepted fields that carry no quote are the only place an unsupported claim can
        # survive validation. They are named so a reviewer reads them rather than trusting
        # the quote rules to have covered them.
        "unquoted_claims": [name for name, value in (
            ("summary_en", context.get("summary_en")),
            ("summary_id", context.get("summary_id")),
            ("anchor_note", context.get("anchor_note"))) if value],
        "changed_by_validator": ((raw_anchor or {}).get("anchor_class")
                                 != (anchor or {}).get("anchor_class")
                                 or (raw_context or {}).get("anchor_status")
                                 != context.get("anchor_status"))}


def _compare(test, expected, result, raw_answer):
    """The shared deterministic comparison, plus the C4 anchor view beside it."""
    comparison = testset.compare(test, expected, result)
    comparison["raw"] = testset._raw_comparison(test, expected, raw_answer,
                                                test["snapshot"]["text_content"])
    comparison["extraction"] = testset._extraction_comparison(test, result, raw_answer)
    comparison["legal_references"] = testset._legal_reference_comparison(test, result)
    return comparison


def run(db, user, keys=None, send_factory=None, dataset=None, source="OFFLINE_FIXTURE",
        expectations=None, max_attempts=1):
    """One C4 round over calibration posts, persisted under its own dataset id.

    The loaded configuration is read first: a process whose prompt, schema, resolver or
    cache identity is not the frozen C4 pair raises before the sender is called.

    ``source`` decides the evidence and the spend. ``OFFLINE_FIXTURE`` needs an injected
    sender, records zero provider requests and is marked as not being accuracy evidence.
    ``PROVIDER`` uses the deployment sender, reserves each call against the paid ceilings,
    and refuses to start without a frozen ground truth and a confirmed expectation.
    """
    if source not in SOURCES:
        raise ValueError("source must be one of %s" % ", ".join(SOURCES))
    dataset = dataset if dataset is not None else load_dataset()
    loaded = require_loaded_configuration()
    plan = selection(dataset, keys)
    if plan["refused_holdout"]:
        raise ValueError("A C4 round runs the calibration subset only; holdout posts "
                         "refused: " + ", ".join(plan["refused_holdout"]))
    if plan["unknown"]:
        raise ValueError("Unknown test case: " + ", ".join(plan["unknown"]))
    if not plan["chosen"]:
        raise ValueError("No calibration post selected")
    if source == "OFFLINE_FIXTURE" and send_factory is None:
        raise ValueError("An offline C4 round needs an injected sender")
    by_key = {str(test.get("key")): test for test in dataset.get("tests") or []}
    frozen = str((dataset.get("ground_truth") or {}).get("status") or "") == "FROZEN"
    if source == "PROVIDER":
        if send_factory is not None:
            raise ValueError("A provider C4 round uses the deployment sender")
        if not frozen:
            raise ValueError("A paid C4 round needs a frozen two-reviewer ground truth")
        unconfirmed = [key for key in plan["chosen"] if not by_key[key].get("expected")]
        if unconfirmed:
            raise ValueError("Confirm the expected answers for " + ", ".join(unconfirmed)
                             + " before a paid round")
    model = ai_provider_config.model("OPENAI_MODEL")
    dataset_id = OFFLINE_DATASET_ID if source == "OFFLINE_FIXTURE" else DATASET_ID
    sender = None
    # One read-only registry snapshot per round: the unified record identifies candidates
    # from the officer-approved registry instead of reporting an empty block.
    candidates = registry_snapshot(db)
    started = datetime.utcnow()
    results, comparisons, anchors = [], [], []
    calls = hits = 0
    usage = {"input_tokens": 0, "output_tokens": 0, "usage_reported": True,
             "cost_usd": 0.0, "cost_status": "REPORTED"}
    for key in plan["chosen"]:
        test = adapt(by_key[key])
        text = test["snapshot"]["text_content"]
        identity = cache_key(test, model, source)
        cached = (testset._cached_result(db, identity, dataset_id)
                  if source == "PROVIDER" else None)
        if cached:
            hits += 1
            row = {"test_key": key, "result_id": test["result_id"], "status": "OK",
                   "cache_key": identity, "cache_hit": True,
                   "attempts": cached.get("attempts"), "usage": cached.get("usage"),
                   "error": None, "seconds": None,
                   "diagnostics": cached.get("diagnostics") or [],
                   "raw_answer": cached.get("raw_answer"), "result": cached.get("result")}
            anchors.append({"test_key": key, **(cached.get("anchor") or {})})
        elif source == "PROVIDER" and not testset._reserve(db, user, key, model, dataset_id):
            row = {"test_key": key, "result_id": test["result_id"], "status": "NOT_RUN",
                   "cache_key": identity, "cache_hit": False, "attempts": 0, "usage": None,
                   "error": "BUDGET_EXHAUSTED", "seconds": None, "diagnostics": [],
                   "result": None}
        else:
            if sender is None:
                sender = send_factory() if send_factory is not None else c4.layer_sender()
            began = monotonic()
            out = c4.run(text, sender, max_attempts=max(1, int(max_attempts)),
                         candidates=candidates)
            elapsed = round(monotonic() - began, 2)
            if source == "PROVIDER":
                calls += 1
            if out.get("usage"):
                usage["input_tokens"] += out["usage"].get("input_tokens") or 0
                usage["output_tokens"] += out["usage"].get("output_tokens") or 0
                if not out["usage"].get("usage_reported"):
                    usage["usage_reported"] = False
                if out["usage"].get("cost_usd") is None:
                    usage["cost_usd"] = None
                    usage["cost_status"] = (out["usage"].get("cost_status")
                                            or "NOT_REPORTED_BY_PROVIDER")
                elif usage["cost_usd"] is not None:
                    usage["cost_usd"] += out["usage"]["cost_usd"]
            row = {"test_key": key, "result_id": test["result_id"],
                   "status": "OK" if out.get("ok") else "FAILED", "cache_key": identity,
                   "cache_hit": False, "attempts": out.get("attempts"), "seconds": elapsed,
                   "usage": out.get("usage"),
                   "error": out.get("detail") or out.get("error"),
                   "diagnostics": out.get("diagnostics") or [],
                   "raw_answer": (out.get("raw") or None) if out.get("ok") else None,
                   "result": (out.get("result") or None) if out.get("ok") else None}
            if out.get("ok"):
                anchors.append({"test_key": key, **anchor_report(
                    out.get("result"), out.get("raw"), out.get("diagnostics"))})
        results.append(row)
        if row["status"] == "OK":
            expected = ((expectations or {}).get(key)
                        if source == "OFFLINE_FIXTURE" else by_key[key].get("expected"))
            comparison = _compare(test, expected or {}, row["result"], row.get("raw_answer"))
            comparison["expected_status"] = ("FIXTURE_LABEL" if source == "OFFLINE_FIXTURE"
                                             else "GROUND_TRUTH")
            comparisons.append(comparison)
    if usage["input_tokens"] == 0 and usage["output_tokens"] == 0:
        usage["usage_reported"] = False
    status = ("COMPLETED" if len(comparisons) == len(results) else
              "FAILED" if not comparisons else "PARTIAL")
    report = testset.build_report(comparisons,
                                  [{"test_key": row["test_key"], "error": row["error"]}
                                   for row in results if row["status"] != "OK"], results)
    report["usage"] = usage
    report["identifiers"] = {field: loaded.get(field) for field in
                             ("contract", "prompt_version", "wire_contract", "resolver",
                              "anchor_vocabulary", "anchor_checks", "date_checks",
                              "geo_checks",
                              "schema_mode")}
    report["cache_identity"] = loaded.get("cache_identity")
    report["source"] = source
    report["evidence"] = (OFFLINE_EVIDENCE if source == "OFFLINE_FIXTURE"
                          else PROVIDER_EVIDENCE)
    report["selection"] = {field: plan[field] for field in
                           ("calibration_size", "holdout_size", "chosen", "refused_holdout")}
    report["anchors"] = anchors
    report["anchor_summary"] = {
        "rejected": [{"test_key": row["test_key"], "value": item.get("value"),
                      "anchor_class": item.get("anchor_class"), "checks": item.get("checks")}
                     for row in anchors for item in row.get("rejected") or []],
        "demotions": [{"test_key": row["test_key"], "codes": row.get("demotions")}
                      for row in anchors if row.get("demotions")],
        "changed_by_validator": [row["test_key"] for row in anchors
                                 if row.get("changed_by_validator")],
        "unquoted_claims": [{"test_key": row["test_key"], "fields": row.get("unquoted_claims")}
                            for row in anchors if row.get("unquoted_claims")]}
    version = 1 + (db.query(testset.AITestSetRun)
                   .filter(testset.AITestSetRun.dataset_id == dataset_id).count())
    db.add(testset.AITestSetRun(
        dataset_id=dataset_id, run_version=version, contract=loaded["contract"],
        prompt_version=loaded["prompt_version"], model=model, status=status,
        requests_used=calls, cache_hits=hits, usage_json=json.dumps(usage),
        results_json=json.dumps(results), comparison_json=json.dumps(comparisons,
                                                                    ensure_ascii=False),
        report_json=json.dumps(report, ensure_ascii=False),
        actor_id=str(getattr(user, "id", "")), actor_name=getattr(user, "email", "") or "",
        started_at=started, completed_at=datetime.utcnow()))
    db.commit()
    return {"dataset_id": dataset_id, "run_version": version, "status": status,
            "contract": loaded["contract"], "prompt_version": loaded["prompt_version"],
            "wire_contract": loaded["wire_contract"],
            "anchor_vocabulary": loaded["anchor_vocabulary"], "model": model,
            "source": source, "evidence": report["evidence"],
            "requests_used": calls, "cache_hits": hits, "usage": usage,
            "results": results, "comparison": comparisons, "report": report}
