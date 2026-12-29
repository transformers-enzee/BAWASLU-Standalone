"""Replay a recorded C4 provider answer through the real C4 runner. Offline, no provider.

The runner is :func:`assessment_layer1_c4_20261225.run`, unchanged: it assembles the real C4
prompt, parses the answer, validates it against the wire contract, records diagnostics,
normalises the reconciliation layer and assembles the unified record. Only the provider call
is replaced - by the exact JSON a paid run returned for the same post - so a replay exercises
every step except the network and the spend.

The fixture holds three real V5 calibration posts and the complete C4 wire answer a paid
provider returned for each, copied from the durable diagnostics store. The post text comes
from the committed dataset, so the pair is the one the paid run used. These are model outputs,
not human labels: a replay proves the pipeline runs end to end on real posts. It is not
accuracy evidence, it is not a benchmark, and it changes no frozen reference.

``C4_RECORDED_REPLAY_20261229_1``.
"""
import json
from pathlib import Path

FIXTURE_VERSION = "C4_RECORDED_REPLAY_20261229_1"
SOURCE_FIXTURE = "C4_REAL_PROVIDER_ANSWERS_20261229_1"
FIXTURE = (Path(__file__).resolve().parents[1]
           / "tests" / "fixtures" / "c4_real_provider_answers_20261229.json")
DATASET = Path(__file__).with_name("ai_test_set_v5_dataset.json")
SCHEMA_MODE = "RECORDED_REPLAY"


def load(path=None):
    """Read the recorded answers and refuse a file that is not the expected fixture.

    The recorded answers are a private evaluation record, so the default source is the
    restricted benchmark store; a path is only ever a caller's own copy.
    """
    if path is None:
        from . import benchmark_private_20261229 as store

        payload = store.artifact_json("fixtures/c4_real_provider_answers_20261229.json")
    else:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("fixture_version") != SOURCE_FIXTURE:
        raise ValueError("Unexpected recorded-answer fixture version")
    if not payload.get("posts"):
        raise ValueError("The recorded-answer fixture has no posts")
    return payload


def entries(payload=None):
    """The recorded posts keyed by test key."""
    return {str(row["key"]): row for row in (payload or load())["posts"]}


def dataset_texts(path=None):
    """Post text by key: the named file, or the restricted private benchmark store.

    The tracked dataset is a manifest with no post text, so the default reads the store and
    raises :class:`PrivateBenchmarkUnavailable` when it is not there. A path is a caller's own
    copy, never a public fallback.
    """
    if path is None:
        from . import benchmark_private_20261229 as store

        return store.texts()
    tests = json.loads(Path(path).read_text(encoding="utf-8"))["tests"]
    return {str(test["key"]): test["snapshot"]["text_content"] for test in tests}


def replay_sender(answer):
    """A sender that returns one recorded provider answer for the real C4 prompt.

    It enforces the same message contract as the deployment sender, so a replay cannot pass
    an answer off as the output of a prompt that was never assembled.
    """
    from .assessment_context_c4_20261225 import WIRE_CONTRACT
    from .assessment_layer1_c4_20261225 import SYSTEM_PROMPT

    if not isinstance(answer, dict) or answer.get("contract") != WIRE_CONTRACT:
        raise ValueError("A recorded %s answer is required" % WIRE_CONTRACT)
    content = json.dumps(answer, ensure_ascii=False)

    def send(messages):
        if (not isinstance(messages, list) or len(messages) != 2
                or messages[0].get("role") != "system"
                or messages[0].get("content") != SYSTEM_PROMPT
                or messages[1].get("role") != "user"
                or "contract: %s" % WIRE_CONTRACT not in messages[1].get("content", "")):
            raise ValueError("Invalid C4 layer prompt contract")
        return {"choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}}

    send.last_status = 200
    send.last_schema_mode = SCHEMA_MODE
    return send


def replay(key, payload=None, **kwargs):
    """Run one recorded post through the real C4 runner and return its run record.

    ``kwargs`` are the runner's own (``candidate_rows``/``candidates``, ``stream``,
    ``authorized_review``, ``diagnostic_context``); nothing here changes the request.
    """
    from . import assessment_layer1_c4_20261225 as layer

    payload = payload or load()
    entry = entries(payload)[key]
    kwargs.setdefault("candidates", payload.get("registry") or ())
    return layer.run(dataset_texts()[key], replay_sender(entry["answer"]), **kwargs)


def replay_all(payload=None, **kwargs):
    """Every recorded post, in key order, as ``{key: run record}``."""
    payload = payload or load()
    return {key: replay(key, payload, **kwargs) for key in sorted(entries(payload))}


__all__ = ["FIXTURE", "FIXTURE_VERSION", "SOURCE_FIXTURE", "SCHEMA_MODE", "load", "entries",
           "dataset_texts", "replay_sender", "replay", "replay_all"]
