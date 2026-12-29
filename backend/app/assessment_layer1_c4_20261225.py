"""C4 execution: prompt assembly, provider call, validation and reconciliation input.

The execution half of the C4 baseline whose contract lives in
:mod:`assessment_context_c4_20261225`. Like the C3 module it is **unconditionally C4** - it
never reads a mode switch and never freezes one at import - so the Group A import-order
defect (a flag set after the layer imported, leaving the request, the schema and the
validator on an older contract while the run record named the newer one) cannot occur here.
A caller that wants C1/C2 keeps calling :mod:`assessment_layer1_20261209`; a caller that
wants C3 keeps calling :mod:`assessment_layer1_c3_20261225`. Both are untouched.

The versions a run records and caches under are fixed and named:

    wire contract   PHASE1_CONTEXT_20261225_C4
    contract        LAYER1_20261225_COMPACT_5
    prompt          LAYER1_PROMPT_20261225_10
    resolver        BAWASLU_GEO_RESOLVER_20261225_1
    anchor classes  C4_EVENT_ANCHOR_20261225_1
    date checks     C4_DATE_CHECKS_20261228_2
    geo checks      C4_GEO_CHECKS_20261228_3

:func:`preflight` reads back the objects a request would actually use - the schema's
contract enum and anchor vocabulary, the assembled prompt and the resolver version - and
reports every way they differ from those constants, so a paid request is never sent on an
unverified load.

Phase 2 stays disabled: the validated result carries no plan and no permission.
"""
import json
import os
import time

from . import ai_provider_config
from .assessment_context_c4_20261225 import (
    ANCHOR_CHECKS_VERSION, ANCHOR_VOCABULARY, ANCHORABLE_CLASSES, ANCHOR_NOTE,
    ANCHOR_STATUSES, COMPACT_CONTRACT,
    DATE_CHECKS_VERSION, DATE_KINDS, DATE_NOTE, GEO_CHECKS_VERSION, GEO_NOTE, PROVINCE_NOTE,
    PROMPT_VERSION, ROLE_NOTE, WIRE_CONTRACT,
    identifiers as context_identifiers, strict_wire_schema, system_prompt as context_prompt,
    validate_phase1_c4, wire_schema,
)
from .assessment_cue_guard_20261209 import escalate
from .assessment_layer1_20261209 import (
    MAX_POST_CHARS, RELEVANCE_NOTE, REPAIR_NOTE, SCHEMA_MODE_OBJECT, SCHEMA_MODE_STRICT,
    SCREENING_NOTE, SYSTEM_PROMPT_COMPACT, assessment_diagnostics,
    _combined_usage, _completion_tokens, _json_content, _truncated, reference_brief,
)
from .assessment_layer1_compact_20261223 import (
    FALLBACK_CODE, INTERPRETATION_NOTE, SCHEMA_NOTE, validate_strict_schema,
)
from .assessment_provider_v13 import usage_summary
from .assessment_registry_cache_20261207 import DraftRegistryCache
from .assessment_scope_20261209 import phase1_record
from .geography_resolution_20261225 import ALIAS_VERSION, RESOLVER_VERSION

CONTRACT = COMPACT_CONTRACT
WIRE = WIRE_CONTRACT

EXPECTED_CONTRACT = "LAYER1_20261225_COMPACT_5"
EXPECTED_PROMPT = "LAYER1_PROMPT_20261225_10"
EXPECTED_WIRE = "PHASE1_CONTEXT_20261225_C4"
EXPECTED_RESOLVER = "BAWASLU_GEO_RESOLVER_20261225_1"
EXPECTED_ANCHOR_VOCABULARY = "C4_EVENT_ANCHOR_20261225_1"
EXPECTED_ANCHOR_CHECKS = "C4_ANCHOR_CHECKS_20261228_4"
EXPECTED_DATE_CHECKS = "C4_DATE_CHECKS_20261228_2"
EXPECTED_GEO_CHECKS = "C4_GEO_CHECKS_20261228_3"

# The compact system prompt names ``incident_date``, which C4 replaces with a typed
# ``dates`` list and a typed anchor. The wording is swapped rather than duplicated so the
# two never drift: a change to the shared sentence fails loudly here instead of leaving C4
# silently stale.
_INCIDENT_DATE_PHRASE = ("an incident_date or event_anchor value must be a verbatim "
                         "substring of its quote")
if _INCIDENT_DATE_PHRASE not in SYSTEM_PROMPT_COMPACT:
    raise RuntimeError("The compact system prompt no longer states the date quote rule; "
                       "update the C4 system prompt to match.")
SYSTEM_PROMPT = SYSTEM_PROMPT_COMPACT.replace(
    _INCIDENT_DATE_PHRASE,
    "a date value must be a verbatim substring of its quote, and an event_anchor value, its "
    "anchor_class and its reported_via must be supported by the post and copied from it")
C4_SYSTEM_MARKER = "its anchor_class and its reported_via must be supported"

MAX_ATTEMPTS = 1


def _strict_enabled():
    """Deployment switch for provider-enforced schema validation. Off unless enabled."""
    return os.getenv("BAWASLU_LAYER1_STRICT_SCHEMA", "0").strip().lower() in (
        "1", "true", "yes", "on")


def schema_mode():
    """The schema mode a C4 run asks the provider for, recorded with the run."""
    return SCHEMA_MODE_STRICT if _strict_enabled() else SCHEMA_MODE_OBJECT


def identifiers():
    """Every version a C4 run records, read from the objects that own them."""
    return context_identifiers()


def layer1_schema():
    """The C4 wire schema, the exact object the request advertises."""
    return wire_schema()


def strict_layer1_schema():
    """The C4 wire schema in the form a strict provider enforces."""
    return strict_wire_schema()


def build_messages(post_text, cache=None, system_prompt=None):
    """Assemble the C4 request: contract line, criteria, anchor/role/date/province rules, schema."""
    if not isinstance(post_text, str) or not post_text.strip():
        raise ValueError("Post text required")
    if len(post_text) > MAX_POST_CHARS:
        raise ValueError("Post text exceeds contract limit")
    brief = reference_brief(cache)
    relevance = "\n".join(
        f"- {r['id']} {r['name_en']} / {r['name_id']}: {r['definition']}"
        for r in brief["relevance"])
    violations = "\n".join(
        f"- {v['id']} {v['name_en']} / {v['name_id']}: {v['definition_en']} "
        f"(Excluded: {v['exclusion_en']})" for v in brief["violations"]
        if v["id"] != FALLBACK_CODE)
    schema = json.dumps(layer1_schema(), separators=(",", ":"))
    user = (
        f"contract: {WIRE_CONTRACT}\n\n"
        f"RELEVANCE CRITERIA\n{relevance}\n\n"
        f"{RELEVANCE_NOTE}\n\n"
        f"VIOLATION TYPES\n{violations}\n\n"
        f"{SCREENING_NOTE}\n\n"
        f"{INTERPRETATION_NOTE}\n\n"
        f"{SCHEMA_NOTE}\n\n"
        f"{context_prompt()}\n\n"
        f"RESPONSE SCHEMA (all keys required, exact nesting)\n{schema}\n\n"
        f"POST\n{post_text}"
    )
    return [{"role": "system", "content": system_prompt or SYSTEM_PROMPT},
            {"role": "user", "content": user}]


def normalise(result, post_text=None, cache=None):
    """Map a validated C4 result to the reconciliation layer shape.

    Only an INCIDENT_LOCATION establishes event geography: an affected place, an
    institutional jurisdiction, an activity place or a mention is never promoted to where
    an incident happened, and a post with no incident place resolves to ``location: None``.
    """
    assessment = result["assessment"]
    geography = result["context"].get("geography") or {}
    incident = [row for row in geography.get("locations") or []
                if str(row.get("role") or "").upper() == "INCIDENT_LOCATION"
                and row.get("province_code")]
    location = None
    if incident:
        provinces = {row["province_code"] for row in incident}
        if len(provinces) == 1:
            regencies = {row["regency_city_code"] for row in incident
                         if row.get("regency_city_code")}
            location = {"province_code": next(iter(provinces)),
                        "regency_code": next(iter(regencies)) if len(regencies) == 1 else None}
    screening = assessment["screening"]
    raised = []
    if post_text:
        screening, raised = escalate(screening, post_text)
    return {"relevance": assessment["relevance"],
            "screening": screening,
            "cue_escalated": raised,
            "candidates": [],
            "location": location,
            "critical_missing": [],
            "scope": phase1_record(result, cache)}


def _run(post_text, send, cache=None, system_prompt=None, max_attempts=MAX_ATTEMPTS):
    """Execute one C4 pass. Returns ok/False with an explicit error on failure.

    No retry, no fallback: the caller that must bound its spend passes ``max_attempts=1``
    (the default here) and gets exactly one provider request. A contract or JSON rejection
    is re-asked once only when the caller explicitly allows a second attempt.
    """
    cache = cache or DraftRegistryCache()
    messages = build_messages(post_text, cache, system_prompt)
    usages = []
    diagnostics = []
    allowed = max(1, int(max_attempts))
    content = None
    for attempt in range(allowed):
        try:
            raw = send(messages)
        except Exception as exc:
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                    "error": type(exc).__name__, "detail": str(exc)[:500],
                    "provider_status": getattr(exc, "status", None),
                    "usage": _combined_usage(usages), "layer": None, "attempts": attempt}
        usages.append(usage_summary(raw.get("usage")))
        choice = (raw.get("choices") or [{}])[0] if isinstance(raw.get("choices"), list) else {}
        content = choice.get("message", {}).get("content") if isinstance(choice, dict) else None
        if _truncated(choice, content, raw):
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                    "error": "TRUNCATED_OUTPUT",
                    "detail": "Provider stopped at the output-token limit; the JSON answer is "
                              "incomplete and was not parsed. Treated as a technical failure.",
                    "raw_text": content,
                    "usage": _combined_usage(usages), "layer": None, "attempts": attempt + 1}
        try:
            body = _json_content(content) if isinstance(content, str) else content
            if isinstance(content, str) and body != content.strip():
                diagnostics.append({"code": "JSON_WRAPPER_STRIPPED", "path": "answer",
                                    "detail": "A fenced block or preamble was removed "
                                              "before parsing; the object is unchanged."})
            parsed = json.loads(body) if isinstance(body, str) else body
            result = validate_phase1_c4(parsed, post_text, cache, diagnostics)
        except ValueError as exc:
            if attempt + 1 >= allowed:
                return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                        "error": type(exc).__name__, "detail": str(exc)[:300],
                        "raw_text": content,
                        "usage": _combined_usage(usages), "layer": None,
                        "attempts": attempt + 1, "diagnostics": diagnostics}
            messages = [messages[0], {"role": "user",
                                      "content": messages[1]["content"]
                                      + REPAIR_NOTE.format(reason=str(exc)[:200])}]
            continue
        except Exception as exc:
            return {"ok": False, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                    "error": type(exc).__name__, "detail": str(exc)[:300],
                    "raw_text": content,
                    "usage": _combined_usage(usages), "layer": None}
        return {"ok": True, "contract": CONTRACT, "prompt_version": PROMPT_VERSION,
                "error": None, "detail": None, "usage": _combined_usage(usages),
                "result": result, "diagnostics": diagnostics, "raw": parsed,
                "raw_text": content,
                "layer": normalise(result, post_text, cache), "attempts": len(usages)}


def _unified(out, post_text, candidates, stream, authorized_review):
    """Assemble the unified record for a successful run, offline, without failing the run.

    The unified layer is deterministic post-processing of the answer this run already
    validated: it makes no provider call and writes nothing. A rejection is recorded as a
    technical status on the run instead of raising into the caller, because a paid answer that
    validated must not be lost to a post-processing defect.
    """
    from . import assessment_unified_c4_20261229 as unified

    if not out.get("ok"):
        return None, None
    try:
        record = unified.assess(post_text, out["raw"], candidate_rows=candidates,
                                stream=stream, diagnostics=out.get("diagnostics") or [],
                                authorized_review=authorized_review)
    except Exception as exc:  # a paid answer must never be lost to post-processing
        return None, {"status": "FAILED", "stage": "UNIFIED_ASSEMBLY",
                      "error": type(exc).__name__, "detail": str(exc)[:500]}
    return record, None


def run(post_text, send, cache=None, system_prompt=None, max_attempts=MAX_ATTEMPTS,
        diagnostic_context=None, candidates=(), stream="SOCIAL_LISTENING",
        authorized_review=None):
    """One C4 pass plus what a run record needs: schema mode, status, duration, diagnostics.

    ``diagnostic_context`` names the run a restricted diagnostic line belongs to
    (``run_id``, ``test_key``, ``dataset_id``), so the preserved raw answer can always be
    traced back to the record that produced it. It never changes the request.

    ``candidates`` is the authorized candidate-registry snapshot the unified record needs to
    identify people; without it the candidate block records ``registry_row_count: 0`` and says
    so rather than returning a silent empty list. ``stream`` names the listening product, and
    ``authorized_review`` is a caller-supplied potential-violation review authorization - none
    of them changes the request, the schema or the prompt.
    """
    started = time.monotonic()
    out = _run(post_text, send, cache, system_prompt, max_attempts)
    out["schema_mode"] = getattr(send, "last_schema_mode", None) or schema_mode()
    out["provider_status"] = getattr(send, "last_status", None)
    out["duration_ms"] = int((time.monotonic() - started) * 1000)
    context = dict(diagnostic_context or {})
    out["diagnostics_file"] = assessment_diagnostics.record(
        source=post_text, contract=out.get("contract"),
        prompt_version=out.get("prompt_version"), schema_mode=out["schema_mode"],
        ok=bool(out.get("ok")), error=out.get("error"), detail=out.get("detail"),
        raw=out.get("raw"), raw_text=out.get("raw_text"),
        validated=out.get("result") or out.get("layer"),
        diagnostics=out.get("diagnostics") or [],
        run_id=context.get("run_id"), test_key=context.get("test_key"),
        dataset_id=context.get("dataset_id"))
    record, unified_error = _unified(out, post_text, candidates, stream, authorized_review)
    out["unified"] = record
    out["unified_error"] = unified_error
    if record is not None and isinstance(out.get("layer"), dict):
        # The reconciliation layer used to carry an empty candidate list and no missing
        # information. Both now come from the same record a reviewer reads.
        out["layer"]["candidates"] = record["candidates"]["candidates"]
        out["layer"]["critical_missing"] = record["critical_missing"]
    return out


def layer_sender(system_prompt=None):
    """Deployment-configured sender for the C4 prompt contract.

    Mirrors the C3 sender: a fixed seed bounds drift, and in strict mode the provider
    enforces the C4 schema and never degrades - a refused schema is reported, not retried
    in another mode. The sender refuses a message list that is not the C4 prompt.
    """
    import httpx
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = ai_provider_config.model("OPENAI_MODEL")
    base = ai_provider_config.base_url()
    prompt = system_prompt or SYSTEM_PROMPT
    if not key or not base.startswith("https://"):
        raise ValueError("Valid deployment-configured AI provider required")
    mode = schema_mode()
    enforced = strict_layer1_schema() if mode == SCHEMA_MODE_STRICT else None

    def _post(client, messages, seeded, strict):
        format_ = ({"type": "json_schema",
                    "json_schema": {"name": "bawaslu_phase1_c4", "strict": True,
                                    "schema": enforced}} if strict
                   else {"type": "json_object"})
        body = {"model": model,
                "max_completion_tokens": ai_provider_config.max_output_tokens(),
                "response_format": format_, "messages": messages}
        if seeded is not None:
            body["seed"] = seeded
        return client.post(base + "/chat/completions",
                           headers={"Authorization": "Bearer " + key}, json=body)

    def send(messages):
        if (not isinstance(messages, list) or len(messages) != 2
                or messages[0].get("role") != "system"
                or messages[0].get("content") != prompt
                or messages[1].get("role") != "user"
                or f"contract: {WIRE_CONTRACT}" not in messages[1].get("content", "")):
            raise ValueError("Invalid C4 layer prompt contract")
        with httpx.Client(timeout=httpx.Timeout(240.0, connect=8.0),
                          follow_redirects=False,
                          transport=httpx.HTTPTransport(retries=0)) as client:
            response = _post(client, messages, ai_provider_config.seed(), bool(enforced))
            send.last_status = response.status_code
            if (not enforced and response.status_code == 400
                    and "seed" in response.text.lower()):
                response = _post(client, messages, None, False)
                send.last_status = response.status_code
            if response.status_code >= 400:
                raise _ProviderRejection(response.status_code, response.text, mode)
            raw = response.json()
        if not isinstance(raw, dict):
            raise ValueError("Invalid assessment response")
        return raw

    send.last_status = None
    send.last_schema_mode = mode
    return send


class _ProviderRejection(RuntimeError):
    """A provider response the layer does not retry. Carries its own status and body."""

    def __init__(self, status, body, mode):
        self.status = status
        self.body = body
        self.schema_mode = mode
        super().__init__("Provider rejected request (HTTP %d): %s" % (status, body[:400]))


def preflight():
    """Read back what a C4 request would actually send and name every mismatch.

    The loaded prompt, the schema's contract enum and anchor vocabulary, the context
    version and the resolver version are read from the live objects, never from the
    constants alone: a process that somehow assembled a C1/C2/C3 request through this path
    is refused before a paid request leaves it. ``problems`` empty means the load is C4.
    """
    schema = layer1_schema()
    strict = strict_layer1_schema()
    properties = ((schema.get("properties") or {}).get("context") or {}).get("properties") or {}
    strict_properties = ((strict.get("properties") or {}).get("context") or {}).get("properties") or {}
    contract_enum = ((schema.get("properties") or {}).get("contract") or {}).get("enum") or []
    strict_enum = ((strict.get("properties") or {}).get("contract") or {}).get("enum") or []
    anchor_enum = (((properties.get("event_anchor") or {}).get("anyOf") or [{}])[0]
                   .get("properties", {}).get("anchor_class", {}).get("enum") or [])
    status_enum = (properties.get("anchor_status") or {}).get("enum") or []
    date_enum = ((properties.get("dates") or {}).get("items", {})
                 .get("properties", {}).get("kind", {}).get("enum") or [])
    messages = build_messages("preflight probe")
    system = messages[0]["content"]
    user = messages[1]["content"]
    loaded = {"contract": CONTRACT, "prompt_version": PROMPT_VERSION,
              "wire_contract": WIRE_CONTRACT, "resolver": RESOLVER_VERSION,
              "aliases": ALIAS_VERSION, "anchor_vocabulary": ANCHOR_VOCABULARY,
              "anchor_checks": ANCHOR_CHECKS_VERSION,
              "date_checks": DATE_CHECKS_VERSION,
              "geo_checks": GEO_CHECKS_VERSION,
              "schema_contract": list(contract_enum),
              "strict_schema_contract": list(strict_enum),
              "schema_anchor_classes": sorted(anchor_enum),
              "strict_schema_anchor_classes": sorted(
                  ((((strict_properties.get("event_anchor") or {}).get("anyOf") or [{}])[0]
                    .get("properties", {}).get("anchor_class", {}).get("enum")) or [])),
              "schema_anchor_statuses": sorted(status_enum),
              "schema_date_kinds": sorted(date_enum),
              "prompt_contract_line": f"contract: {WIRE_CONTRACT}" in user,
              "prompt_has_anchor_note": ANCHOR_NOTE.splitlines()[0] in user,
              "prompt_has_role_note": ROLE_NOTE.splitlines()[0] in user,
              "prompt_has_geo_note": GEO_NOTE.splitlines()[0] in user,
              "prompt_has_date_note": DATE_NOTE.splitlines()[0] in user,
              "prompt_has_province_note": PROVINCE_NOTE.splitlines()[0] in user,
              "system_prompt_is_c4": C4_SYSTEM_MARKER in system,
              "schema_mode": schema_mode(),
              "strict_schema_problems": validate_strict_schema(strict)}
    problems = []
    if loaded["contract"] != EXPECTED_CONTRACT:
        problems.append("contract %s" % loaded["contract"])
    if loaded["prompt_version"] != EXPECTED_PROMPT:
        problems.append("prompt %s" % loaded["prompt_version"])
    if loaded["wire_contract"] != EXPECTED_WIRE:
        problems.append("wire contract %s" % loaded["wire_contract"])
    if loaded["resolver"] != EXPECTED_RESOLVER:
        problems.append("resolver %s" % loaded["resolver"])
    if loaded["anchor_vocabulary"] != EXPECTED_ANCHOR_VOCABULARY:
        problems.append("anchor vocabulary %s" % loaded["anchor_vocabulary"])
    if loaded["anchor_checks"] != EXPECTED_ANCHOR_CHECKS:
        problems.append("anchor checks %s" % loaded["anchor_checks"])
    if loaded["date_checks"] != EXPECTED_DATE_CHECKS:
        problems.append("date checks %s" % loaded["date_checks"])
    if loaded["geo_checks"] != EXPECTED_GEO_CHECKS:
        problems.append("geo checks %s" % loaded["geo_checks"])
    if loaded["schema_contract"] != [EXPECTED_WIRE]:
        problems.append("schema enum %s" % ",".join(loaded["schema_contract"]))
    if loaded["strict_schema_contract"] != [EXPECTED_WIRE]:
        problems.append("strict schema enum %s" % ",".join(loaded["strict_schema_contract"]))
    if loaded["schema_anchor_classes"] != sorted(ANCHORABLE_CLASSES):
        problems.append("schema anchor classes %s" % ",".join(loaded["schema_anchor_classes"]))
    if loaded["strict_schema_anchor_classes"] != sorted(ANCHORABLE_CLASSES):
        problems.append("strict schema anchor classes %s"
                        % ",".join(loaded["strict_schema_anchor_classes"]))
    if loaded["schema_anchor_statuses"] != sorted(ANCHOR_STATUSES):
        problems.append("schema anchor statuses %s" % ",".join(loaded["schema_anchor_statuses"]))
    if loaded["schema_date_kinds"] != sorted(DATE_KINDS):
        problems.append("schema date kinds %s" % ",".join(loaded["schema_date_kinds"]))
    if not loaded["prompt_contract_line"]:
        problems.append("prompt contract line missing")
    if not loaded["prompt_has_anchor_note"]:
        problems.append("prompt anchor note missing")
    if not loaded["prompt_has_role_note"]:
        problems.append("prompt role note missing")
    if not loaded["prompt_has_geo_note"]:
        problems.append("prompt geo note missing")
    if not loaded["prompt_has_date_note"]:
        problems.append("prompt date note missing")
    if not loaded["prompt_has_province_note"]:
        problems.append("prompt province note missing")
    if not loaded["system_prompt_is_c4"]:
        problems.append("system prompt is not the C4 wording")
    if loaded["strict_schema_problems"]:
        problems.append("strict schema unsupported: %d problem(s)"
                        % len(loaded["strict_schema_problems"]))
    return {"loaded": loaded, "problems": problems}
