"""Province-first deterministic geographic resolution over the bundled registry.

Versioned apart from every frozen contract: this module adds a resolver, it changes no
existing one. No provider, database or network IO.

Rules it enforces:

* **Province first.** A province is reported only when the source supports it, either as
  an explicit province name (``EXPLICIT``) or through a Kabupaten/Kota whose registry row
  names its province (``REGISTRY_DERIVED``). Anything else is ``UNKNOWN``.
* **Longest match wins.** A shorter alias inside a longer matched administrative name is
  suppressed, so ``Padang`` inside ``Kabupaten Padang Pariaman`` is not Kota Padang and
  ``Pariaman`` inside it is not Kota Pariaman.
* **A derived province is never dressed up as an explicit one.** ``basis`` says which it
  is, and ``derived_from`` says whether the row's own quote or the post supplied it.
* **Every relevant province is preserved.** The resolver never picks one when a source
  supports several.
* **A post-level scan can supply a province, never a place.** It only fills the province
  of a location the answer already reported, only when the post establishes exactly one
  province, and never a regency. It cannot create an incident location.
"""
import json
import re
from pathlib import Path

from .geography import (
    PROVINCES, REGENCIES, PROVINCE_BY_CODE, REGENCY_BY_CODE, INDONESIAN_PROVINCE_ALIASES,
)

RESOLVER_VERSION = "BAWASLU_GEO_RESOLVER_20261225_1"
ALIASES = json.loads(Path(__file__).with_name("geography_aliases_20261225.json")
                     .read_text(encoding="utf-8"))
ALIAS_VERSION = ALIASES.get("version") or ""

EXPLICIT = "EXPLICIT"
REGISTRY_DERIVED = "REGISTRY_DERIVED"
UNKNOWN = "UNKNOWN"

# The role vocabulary of the C3 contract, mapped to the bucket each role may fill. A role
# absent from this map (MENTION_ONLY, PUBLISHER) fills no geography bucket at all.
ROLE_BUCKETS = {"INCIDENT_LOCATION": "event",
                "AFFECTED_LOCATION": "affected",
                "ACTIVITY_LOCATION": "activity",
                "INSTITUTIONAL_JURISDICTION": "jurisdiction"}

MIN_ALIAS = 4


def _plain(value):
    return " ".join(re.findall(r"[^\W_]+", str(value or "").casefold()))


def _find(text, alias):
    """Whole-word occurrences of an alias, tolerant of punctuation and spacing."""
    if not text or not alias:
        return []
    pattern = r"(?<!\w)" + r"\W+".join(re.escape(word) for word in alias.split()) + r"(?!\w)"
    return list(re.finditer(pattern, text, re.IGNORECASE))


def _regency_aliases(name):
    plain = _plain(name)
    out = {plain}
    if plain.startswith("kabupaten "):
        out.update({plain[10:], "kab " + plain[10:]})
    elif plain.startswith("kota administrasi "):
        out.update({plain[18:], "kota " + plain[18:]})
    elif plain.startswith("kota "):
        out.add(plain[5:])
    return out


def _add(index, alias, row, full):
    if len(alias) < MIN_ALIAS:
        return
    entry = index.setdefault(alias, {"full": full, "rows": []})
    entry["rows"].append(row)


def _build_indexes():
    """Alias -> rows, plus whether the alias is a full administrative name.

    ``full`` is what keeps a bare place word out of a longer name: ``kabupaten padang
    pariaman`` and ``kota surakarta`` may match inside a venue string, while the short alias
    ``padang`` may only match when the reported mention *is* that name. Without the rule,
    ``TPS 05 Padang Toboh`` resolved to Kota Padang and ``Kabupaten Padang Pariaman`` to
    Kota Padang plus Kota Pariaman.
    """
    regencies, provinces = {}, {}
    for row in REGENCIES:
        plain = _plain(row.get("name"))
        target = {"regency_city_code": str(row["code"]), "regency_city": row["name"],
                  "province_code": str(row["province_code"])}
        for alias in _regency_aliases(row.get("name")):
            _add(regencies, alias, target, alias == plain)
    for row in PROVINCES:
        provinces[_plain(row.get("name"))] = str(row["code"])
    for code, names in INDONESIAN_PROVINCE_ALIASES.items():
        for name in names:
            provinces.setdefault(_plain(name), str(code))
    for entry in ALIASES.get("places") or []:
        row = REGENCY_BY_CODE.get(str(entry.get("regency_city_code")))
        if row is None:
            continue
        _add(regencies, _plain(entry.get("alias")),
             {"regency_city_code": str(row["code"]), "regency_city": row["name"],
              "province_code": str(row["province_code"])}, False)
    for entry in ALIASES.get("provinces") or []:
        if str(entry.get("province_code")) in PROVINCE_BY_CODE:
            provinces[_plain(entry.get("alias"))] = str(entry["province_code"])
    return regencies, provinces


REGENCY_INDEX, PROVINCE_INDEX = _build_indexes()


def province_row(code):
    """Registry province plus its Indonesian name, so a display never shows one only."""
    row = PROVINCE_BY_CODE.get(str(code or "")) or {}
    names = INDONESIAN_PROVINCE_ALIASES.get(str(code or "")) or []
    return {"province_code": str(code or ""), "province": row.get("name", ""),
            "province_name_id": names[0] if names else row.get("name", "")}


def _province_code(name):
    return PROVINCE_INDEX.get(_plain(name), "")


def _matches(text):
    """All administrative matches in a text, longest first, shorter ones suppressed.

    A short alias is used only when the text *is* that alias, so ``Padang Toboh`` is a
    village name and not Kota Padang.
    """
    plain = _plain(text)
    found = []
    for alias, entry in REGENCY_INDEX.items():
        if not entry["full"] and plain != alias:
            continue
        for match in _find(text, alias):
            found.append({"start": match.start(), "end": match.end(), "length": len(alias),
                          "kind": "REGENCY", "rows": entry["rows"], "mention": match.group(0)})
    for alias, code in PROVINCE_INDEX.items():
        for match in _find(text, alias):
            found.append({"start": match.start(), "end": match.end(), "length": len(alias),
                          "kind": "PROVINCE", "rows": [{"province_code": code}],
                          "mention": match.group(0)})
    found.sort(key=lambda item: (-item["length"], item["start"]))
    kept = []
    for item in found:
        inside = any(other["start"] <= item["start"] and item["end"] <= other["end"]
                     and other["length"] > item["length"] for other in kept)
        if not inside:
            kept.append(item)
    return sorted(kept, key=lambda item: item["start"])


def resolve_place(mention, quote, province_hint=""):
    """Resolve one reported place from its own mention and quote.

    ``province_hint`` is the answer's own ``province`` field, which the contract already
    guarantees to be a verbatim part of ``quote``. A hint that names no registry province
    is ignored rather than trusted.
    """
    hint = _province_code(province_hint)
    matches = _matches(mention)
    evidence_source = "MENTION" if matches else ""
    if not matches:
        matches = _matches(quote)
        evidence_source = "QUOTE" if matches else ""
    regency_hits = [item for item in matches if item["kind"] == "REGENCY"]
    province_hits = [item for item in matches if item["kind"] == "PROVINCE"]
    candidates = [row for item in regency_hits for row in item["rows"]]
    if hint:
        candidates = [row for row in candidates if row["province_code"] == hint]
    provinces = {row["province_code"] for row in candidates}
    if not provinces:
        provinces = {item["rows"][0]["province_code"] for item in province_hits}
    resolved_mention = matches[0]["mention"] if matches else ""
    result = {"mention": mention, "quote": quote, "resolved_mention": resolved_mention,
              "province_code": "", "province": "", "province_name_id": "",
              "regency_city_code": "", "regency_city": "",
              "basis": UNKNOWN, "derived_from": "", "ambiguity": None,
              "evidence_source": evidence_source, "candidates": candidates}
    if hint:
        result.update(province_row(hint), basis=EXPLICIT, derived_from="ROW_LEVEL")
        if len(candidates) == 1:
            result.update(regency_city_code=candidates[0]["regency_city_code"],
                          regency_city=candidates[0]["regency_city"])
        elif len(candidates) > 1:
            result["ambiguity"] = "AMBIGUOUS_REGENCY"
        return result
    if len(provinces) > 1:
        result["ambiguity"] = "MULTIPLE_PROVINCES"
        return result
    if len(provinces) == 1:
        code = next(iter(provinces))
        result.update(province_row(code), basis=REGISTRY_DERIVED, derived_from="ROW_LEVEL")
        if len(candidates) == 1:
            result.update(regency_city_code=candidates[0]["regency_city_code"],
                          regency_city=candidates[0]["regency_city"])
        elif len(candidates) > 1:
            result["ambiguity"] = "AMBIGUOUS_REGENCY"
    return result


def post_provinces(source):
    """Provinces the post's own text establishes, with the span that establishes each."""
    found = {}
    for item in _matches(source):
        if item["kind"] == "REGENCY":
            for row in item["rows"]:
                entry = found.setdefault(row["province_code"],
                                         {"basis": REGISTRY_DERIVED, "evidence": []})
                entry["evidence"].append({"mention": item["mention"], "quote": item["mention"],
                                          "source": "POST"})
        else:
            code = item["rows"][0]["province_code"]
            entry = found.setdefault(code, {"basis": EXPLICIT, "evidence": []})
            entry["basis"] = EXPLICIT
            entry["evidence"].append({"mention": item["mention"], "quote": item["mention"],
                                      "source": "POST"})
    return [dict(province_row(code), basis=entry["basis"], evidence=entry["evidence"])
            for code, entry in sorted(found.items())]


def attribute_geography(locations, source):
    """Resolve every reported place, then bucket the provinces by the role of the row."""
    post = post_provinces(source)
    single = post[0] if len(post) == 1 else None
    resolved = []
    for row in locations or []:
        place = resolve_place(row.get("mention", ""), row.get("quote", ""),
                             row.get("province") or "")
        if not place["province_code"] and single is not None:
            place.update(province_row(single["province_code"]), basis=REGISTRY_DERIVED,
                         derived_from="POST_LEVEL", post_evidence=single["evidence"])
        resolved.append(dict(row, **place))
    buckets = {"event": [], "affected": [], "activity": [], "jurisdiction": []}
    for place in resolved:
        bucket = ROLE_BUCKETS.get(str(place.get("role") or "").upper())
        if bucket and place["province_code"] and place["province_code"] not in buckets[bucket]:
            buckets[bucket].append(place["province_code"])
    provinces = {}
    for place in resolved:
        code = place["province_code"]
        if not code:
            continue
        entry = provinces.setdefault(code, dict(province_row(code), basis=REGISTRY_DERIVED,
                                                evidence=[], roles=[]))
        if place.get("derived_from") == "ROW_LEVEL" and place["basis"] == EXPLICIT:
            entry["basis"] = EXPLICIT
        entry["evidence"].append({"mention": place["mention"], "quote": place["quote"],
                                  "source": place.get("derived_from") or "ROW_LEVEL"})
        role = str(place.get("role") or "").upper()
        if role and role not in entry["roles"]:
            entry["roles"].append(role)
    for code, entry in provinces.items():
        if any(item["province_code"] == code and item["basis"] == EXPLICIT for item in post):
            entry["basis"] = EXPLICIT
    return {"resolver_version": RESOLVER_VERSION, "alias_version": ALIAS_VERSION,
            "post_provinces": post,
            "provinces": [provinces[code] for code in sorted(provinces)],
            "locations": resolved,
            "event_provinces": buckets["event"],
            "affected_provinces": buckets["affected"],
            "activity_provinces": buckets["activity"],
            "jurisdiction_provinces": buckets["jurisdiction"],
            "unknown_locations": [place["mention"] for place in resolved
                                  if not place["province_code"]],
            "multi_province": len(provinces) > 1}
