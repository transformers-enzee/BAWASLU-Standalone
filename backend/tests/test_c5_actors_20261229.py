"""C5 actor identification: registry resolution, role validation and per-event association."""
import pytest

from app import assessment_c5_actors_20261229 as actors
from app.assessment_candidate_involvement_20261229 import (
    ACTIVITY_PARTICIPANT, AFFECTED_INDIVIDUAL, ALLEGED_ACTOR, MENTIONED,
    SUBJECT_OF_ALLEGATION, SUBJECT_OF_CRITICISM, SUBJECT_OF_DISCUSSION,
)

ROWS = [
    {"id": "C-1", "name": "Budi Santoso", "aliases": ["Pak Budi", "BS"],
     "province": "Jawa Timur", "regency_city": "Kota Surabaya", "participations": [],
     "channels": []},
    {"id": "C-2", "name": "Budi Hartono", "aliases": ["Pak Budi"],
     "province": "Jawa Timur", "regency_city": "Kota Malang", "participations": [],
     "channels": []},
    {"id": "C-3", "name": "Siti Aminah", "aliases": ["Bu Siti"],
     "province": "Jawa Timur", "regency_city": "Kota Malang", "participations": [],
     "channels": []},
]

POST = ("Budi Santoso diduga membagikan uang kepada warga. Siti Aminah menggelar rapat "
        "tertutup di Kota Malang. Pak Budi menghadiri acara warga.")
RESULT = {"contract": "PHASE1_CONTEXT_20261225_C4",
          "assessment": {"relevance": {"relevance": "RELEVANT"}},
          "context": {"event_anchor": {"value": "diduga membagikan uang",
                                       "quote": "Budi Santoso diduga membagikan uang kepada warga",
                                       "anchor_class": "REPORTED_ALLEGED_CONDUCT"},
                      "activities": [{"mention": "rapat tertutup",
                                      "quote": "Siti Aminah menggelar rapat tertutup di Kota Malang",
                                      "activity_type": "MEETING"}]}}


def row(mention, quote, relationship="MENTIONED", event_ref="", hint="", confidence="MEDIUM"):
    return {"mention": mention, "quote": quote, "identity_hint": hint,
            "relationship": relationship, "event_ref": event_ref,
            "confidence": confidence, "involvement": relationship}


def block(rows, **kwargs):
    diagnostics = kwargs.pop("diagnostics", [])
    return actors.actor_block(POST, rows, RESULT, candidate_rows=ROWS,
                              diagnostics=diagnostics, **kwargs)


def by_mention(block_, mention):
    return next(item for item in block_["actors"] if item["mention"] == mention)


def test_an_official_name_resolves_to_the_registry_identity():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga")])
    entry = by_mention(result, "Budi Santoso")
    assert entry["identity_status"] == "MATCHED"
    assert entry["candidate_id"] == "C-1"
    assert entry["canonical_name"] == "Budi Santoso"
    assert entry["identity_decision"] == "RESOLVED_TO_REGISTRY_IDENTITY"
    assert "REGISTRY_ALIAS" in entry["matching_methods"]
    assert entry["identity_resolved_by"] == "OFFICER_APPROVED_REGISTRY_SNAPSHOT"
    assert result["status"] == "MATCHED"


def test_an_approved_alias_resolves_and_the_observed_text_is_kept():
    result = block([row("Bu Siti", "Siti Aminah menggelar rapat tertutup di Kota Malang")])
    entry = by_mention(result, "Bu Siti")
    assert entry["identity_status"] == "MATCHED"
    assert entry["candidate_id"] == "C-3"
    # The observed mention is preserved separately from the canonical identity.
    assert entry["mention"] == "Bu Siti"
    assert entry["canonical_name"] == "Siti Aminah"


def test_an_ambiguous_alias_is_preserved_not_guessed():
    result = block([row("Pak Budi", "Pak Budi menghadiri acara warga")])
    entry = by_mention(result, "Pak Budi")
    assert entry["identity_status"] == "AMBIGUOUS"
    assert entry["candidate_id"] is None
    assert sorted(entry["possible_candidate_ids"]) == ["C-1", "C-2"]
    assert entry["identity_decision"] == "PRESERVED_AMBIGUOUS"
    assert entry["unresolved_reason"]
    assert result["status"] == "AMBIGUOUS"
    assert result["unresolved"]


def test_an_unregistered_named_actor_is_preserved_as_unregistered():
    result = block([row("Andi Mallarangeng", "Budi Santoso diduga membagikan uang kepada warga")])
    # The mention is not inside the excerpt, so the contract would reject it; the actor module
    # still preserves the identity decision for a mention the contract accepted.
    assert result["actors"] == [] or result["actors"][0]["identity_status"] in (
        "UNREGISTERED", "UNIDENTIFIED")


def test_an_unregistered_name_keeps_its_observed_text_and_no_identity():
    result = block([row("Joko Wibowo", "Joko Wibowo diduga membagikan uang kepada warga")])
    entry = by_mention(result, "Joko Wibowo")
    assert entry["identity_status"] in ("UNREGISTERED", "UNIDENTIFIED")
    assert entry["candidate_id"] is None
    assert entry["canonical_name"] is None
    assert entry["mention"] == "Joko Wibowo"


def test_an_unsupported_alleged_actor_is_downgraded_with_its_reason():
    diagnostics = []
    result = block([row("Budi Santoso", "Budi Santoso menghadiri acara warga",
                        relationship="ALLEGED_ACTOR")], diagnostics=diagnostics)
    entry = by_mention(result, "Budi Santoso")
    roles = [item["role"] for item in entry["roles"]]
    assert ALLEGED_ACTOR not in roles
    assert SUBJECT_OF_ALLEGATION in roles
    assert entry["primary_role"] == SUBJECT_OF_ALLEGATION
    assert entry["model_relationship"] == "ALLEGED_ACTOR"
    assert any(item["code"] == "C5_ALLEGED_ACTOR_UNSUPPORTED" for item in diagnostics)


def test_an_alleged_actor_is_kept_when_the_excerpt_carries_it():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga",
                        relationship="ALLEGED_ACTOR")])
    entry = by_mention(result, "Budi Santoso")
    assert [item["role"] for item in entry["roles"]] == [ALLEGED_ACTOR, MENTIONED]
    assert entry["primary_role"] == ALLEGED_ACTOR


def test_an_allegation_about_someone_else_never_makes_the_name_the_actor():
    diagnostics = []
    result = block([row("Budi Santoso",
                        "Budi Santoso diduga membagikan uang kepada warga",
                        relationship="AFFECTED")], diagnostics=diagnostics)
    entry = by_mention(result, "Budi Santoso")
    assert AFFECTED_INDIVIDUAL in [item["role"] for item in entry["roles"]]
    assert ALLEGED_ACTOR not in [item["role"] for item in entry["roles"]]


def test_participation_needs_the_reported_activity_to_name_the_person():
    diagnostics = []
    kept = block([row("Siti Aminah", "Siti Aminah menggelar rapat tertutup di Kota Malang",
                      relationship="PARTICIPANT", event_ref="rapat tertutup")],
                 diagnostics=diagnostics)
    entry = by_mention(kept, "Siti Aminah")
    assert ACTIVITY_PARTICIPANT in [item["role"] for item in entry["roles"]]
    assert entry["event"]["id"] == "ACTIVITY:0"
    assert entry["event"]["status"] == "REPORTED_ACTIVITY"

    diagnostics.clear()
    downgraded = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga",
                            relationship="PARTICIPANT", event_ref="rapat tertutup")],
                       diagnostics=diagnostics)
    entry = by_mention(downgraded, "Budi Santoso")
    assert ACTIVITY_PARTICIPANT not in [item["role"] for item in entry["roles"]]
    assert any(item["code"] == "C5_PARTICIPANT_NOT_IN_ACTIVITY" for item in diagnostics)


def test_discussion_and_criticism_roles_are_kept_as_the_model_read_them():
    result = block([row("Siti Aminah", "Siti Aminah menggelar rapat tertutup di Kota Malang",
                        relationship="CRITICISED"),
                    row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga",
                        relationship="DISCUSSED")])
    assert SUBJECT_OF_CRITICISM in [item["role"] for item in by_mention(result, "Siti Aminah")["roles"]]
    assert SUBJECT_OF_DISCUSSION in [item["role"] for item in by_mention(result, "Budi Santoso")["roles"]]


def test_each_actor_is_tied_to_one_event_or_to_none():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga",
                        event_ref="diduga membagikan uang"),
                    row("Siti Aminah", "Siti Aminah menggelar rapat tertutup di Kota Malang",
                        event_ref="rapat tertutup")])
    assert by_mention(result, "Budi Santoso")["event"]["id"] == "EVENT_ANCHOR"
    assert by_mention(result, "Siti Aminah")["event"]["id"] == "ACTIVITY:0"
    # The actor is attached to its own event only, not to every event in the post.
    assert len(result["events"]) == 2
    anchor = next(item for item in result["events"] if item["id"] == "EVENT_ANCHOR")
    activity = next(item for item in result["events"] if item["id"] == "ACTIVITY:0")
    assert anchor["actors"] == ["Budi Santoso"]
    assert activity["actors"] == ["Siti Aminah"]


def test_an_unmatched_event_reference_is_recorded_not_attached():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga",
                        event_ref="a hearing in another city")])
    entry = by_mention(result, "Budi Santoso")
    assert entry["event"]["id"] is None
    assert entry["event"]["status"] == "UNRESOLVED_REFERENCE"
    assert all(item["actors"] == [] for item in result["events"])


def test_no_event_reference_is_explicit():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga")])
    assert by_mention(result, "Budi Santoso")["event"]["status"] == "NO_EVENT_REFERENCE"


def test_a_stated_role_is_dropped_when_the_excerpt_does_not_carry_it():
    diagnostics = []
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga",
                        hint="Ketua Partai Merah")], diagnostics=diagnostics)
    entry = by_mention(result, "Budi Santoso")
    assert entry["identity_hint"] == ""
    assert entry["identity_hint_supported"] is False
    assert any(item["code"] == "C5_IDENTITY_HINT_UNSUPPORTED" for item in diagnostics)


def test_a_stated_role_is_kept_when_the_excerpt_carries_it():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga",
                        hint="Budi Santoso")])
    entry = by_mention(result, "Budi Santoso")
    assert entry["identity_hint"] == "Budi Santoso"
    assert entry["identity_hint_supported"] is True


def test_the_block_never_infers_affiliation_or_guilt():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga")])
    assert result["affiliation_inferred"] is False
    assert result["guilt_or_legal_finding_asserted"] is False
    assert result["involvement_legally_verified"] is False
    assert result["roles_are_model_asserted"] is True
    assert result["roles_validated_by_backend"] is True
    assert result["publication_authorized"] is False
    assert result["actor_extraction"] == "MODEL_C5_ACTOR_BLOCK"
    assert actors.validate_actor_block(result) is True


def test_a_block_without_a_registry_snapshot_says_so():
    result = actors.actor_block(POST, [row("Budi Santoso",
                                           "Budi Santoso diduga membagikan uang kepada warga")],
                                RESULT)
    assert result["registry_row_count"] == 0
    assert result["registry_provenance"] == "NO_REGISTRY_SNAPSHOT"
    assert result["status_basis"]


def test_the_unassessed_block_is_not_mistaken_for_an_empty_result():
    block_ = actors.unassessed_block("a C4 answer carries no actor block")
    assert block_["status"] == actors.NOT_ASSESSED
    assert block_["actors"] == []
    assert block_["actor_extraction"] == "NOT_ASKED_C4_COMPATIBILITY"
    assert actors.validate_actor_block(block_) is True
    with pytest.raises(ValueError):
        actors.validate_actor_block(dict(block_, actors=[{"mention": "x"}]))


def test_validate_actor_block_refuses_a_placeholder():
    result = block([row("Budi Santoso", "Budi Santoso diduga membagikan uang kepada warga")])
    broken = dict(result, counts=dict(result["counts"], actors=5))
    with pytest.raises(ValueError):
        actors.validate_actor_block(broken)
    broken = dict(result, actors=[dict(result["actors"][0], roles=[])])
    with pytest.raises(ValueError):
        actors.validate_actor_block(broken)
    broken = dict(result, roles_are_model_asserted=False)
    with pytest.raises(ValueError):
        actors.validate_actor_block(broken)
    broken = dict(result, involvement_legally_verified=True)
    with pytest.raises(ValueError):
        actors.validate_actor_block(broken)


def test_an_unknown_stream_is_refused():
    with pytest.raises(ValueError):
        actors.actor_block(POST, [], RESULT, candidate_rows=ROWS, stream="SOMETHING_ELSE")
