"""Two-layer assessment: Layer 1, independent Layer 2, then reconciliation.

No database write and no publication: the caller decides what to persist. A
technical failure in either layer routes to RETRY and is never treated as a
clear.
"""
from .assessment_layer1_20261209 import run_layer1
from .assessment_layer2_20261209 import CONTRACT as LAYER2_CONTRACT, run_layer2
from .assessment_reconciliation_20261209 import route

CONTRACT = "DUAL_LAYER_20261209_DRAFT_1"


def _usage(first, second):
    if not first:
        return second
    if not second:
        return first
    if first.get("usage_reported") and second.get("usage_reported"):
        return {"input_tokens": (first.get("input_tokens") or 0) + (second.get("input_tokens") or 0),
                "output_tokens": (first.get("output_tokens") or 0) + (second.get("output_tokens") or 0),
                "usage_reported": True, "cost_usd": None,
                "cost_status": "NOT_REPORTED_BY_PROVIDER"}
    return {"input_tokens": None, "output_tokens": None, "usage_reported": False,
            "cost_usd": None, "cost_status": "NOT_REPORTED_BY_PROVIDER"}


def shadow_record(post_text, send=None, send_layer2=None, cache=None):
    """Best-effort dual-layer record stored next to a legacy label.

    Never raises: an unavailable provider or a broken layer is recorded as a
    failure so the legacy assessment still saves.
    """
    try:
        if send is None:
            from .assessment_layer1_20261209 import layer_sender
            send = layer_sender()
        if send_layer2 is None:
            from .assessment_layer2_20261209 import layer2_sender
            send_layer2 = layer2_sender()
        out = run_dual_layer(post_text, send, send_layer2, cache)
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "detail": str(exc)[:200]}
    return {"ok": out["ok"], "routing": out["routing"],
            "layer1": (out["layer1"] or {}).get("layer"),
            "layer2": (out["layer2"] or {}).get("layer"),
            "usage": out["usage"]}


def run_dual_layer(post_text, send, send_layer2=None, cache=None):
    """Run both layers and return their routing decision."""
    layer1 = run_layer1(post_text, send, cache)
    if not layer1["ok"]:
        return {"ok": False, "contract": CONTRACT, "layer1": layer1, "layer2": None,
                "routing": route(None, None, technical_failure=True),
                "usage": layer1.get("usage")}
    layer2 = run_layer2(post_text, send_layer2 or send, cache)
    if not layer2["ok"]:
        return {"ok": False, "contract": CONTRACT, "layer1": layer1, "layer2": layer2,
                "routing": route(None, None, technical_failure=True),
                "usage": _usage(layer1.get("usage"), layer2.get("usage"))}
    decision = route(layer1["layer"], layer2["layer"])
    decision["contract"] = CONTRACT
    decision["layer2_contract"] = LAYER2_CONTRACT
    return {"ok": True, "contract": CONTRACT, "layer1": layer1, "layer2": layer2,
            "routing": decision,
            "usage": _usage(layer1.get("usage"), layer2.get("usage"))}
