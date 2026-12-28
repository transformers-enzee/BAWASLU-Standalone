"""Historical, coarse candidate appearances, recorded only after officer verification.

No crawling, geolocation, AI inference, current-position tracking or map coordinates.
Candidate jurisdiction is never used to guess an appearance location.
"""
import ipaddress
import re
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit
from sqlalchemy import select
from .access import allowed, audit, has
from .models import CandidatePublicAppearance, WatchlistItem
from .geography import province_code_for, province_name_for

_REGION = re.compile(r"^[^\d\/\\@#;:!?<>]{2,100}$", re.UNICODE)
_COUNTRY = re.compile(r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .'-]{1,99}$")
_PUBLICATION_DELAY = 2  # Day-level reporting only; no same-day or live information.


def _appearance_json(row):
    if not row:
        return None
    domestic = row.country == 'Indonesia'
    place = row.province if domestic else ', '.join(x for x in (row.city, row.country) if x)
    return {
        'id': str(row.id), 'event_date': row.event_date.isoformat(),
        'location': place, 'country': row.country,
        'province': row.province if domestic else '',
        'city': row.city if not domestic else '',
        'source_url': row.source_url, 'source_title': row.source_title,
        'evidence_excerpt': row.evidence_excerpt,
        'status': 'VERIFIED', 'verification': 'OFFICER_VERIFIED_PUBLIC_APPEARANCE',
        'historical_only': True,
    }


def _candidate(db, profile, candidate_id):
    if not has(profile, 'view_intelligence'):
        raise PermissionError('Candidate intelligence access is required')
    if not str(candidate_id or '').isdigit():
        raise ValueError('Valid candidate ID required')
    candidate = db.get(WatchlistItem, int(candidate_id))
    if not candidate or candidate.type != 'Candidate' or candidate.status == 'Archived' or not allowed(profile, candidate):
        raise PermissionError('Candidate unavailable')
    return candidate


def _authorized_reviewer(profile):
    if not (has(profile, 'manage_watchlist') and has(profile, 'verify_evidence')):
        raise PermissionError('Verified public appearances require Manage Watchlist and Verify Evidence permissions')


def _public_url(raw):
    value = raw.strip() if isinstance(raw, str) else ''
    if len(value) > 1500:
        raise ValueError('Source URL is too long')
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ''
        if parsed.scheme != 'https' or not host or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise ValueError('A public HTTPS evidence URL is required')
        if host.lower() == 'localhost' or host.lower().endswith('.localhost'):
            raise ValueError('A public HTTPS evidence URL is required')
        try:
            if not ipaddress.ip_address(host).is_global:
                raise ValueError('A public HTTPS evidence URL is required')
        except ValueError as exc:
            if 'public HTTPS' in str(exc):
                raise
    except (ValueError, TypeError):
        raise ValueError('A public HTTPS evidence URL is required') from None
    return value


def _trimmed(data, key, limit):
    raw = data.get(key, '')
    if not isinstance(raw, str):
        raise ValueError(f'Invalid {key}')
    value = ' '.join(raw.split())
    if len(value) > limit:
        raise ValueError(f'{key} is too long')
    return value


def _validate(data):
    if not isinstance(data, dict) or data.get('confirmed') is not True:
        raise ValueError('Explicit verification confirmation is required')
    try:
        day = date.fromisoformat(data.get('event_date', ''))
    except (TypeError, ValueError):
        raise ValueError('A valid historical event date is required') from None
    if day > date.today() - timedelta(days=_PUBLICATION_DELAY):
        raise ValueError('Only historical events at least two calendar days old may be recorded')
    if day.year < 2000:
        raise ValueError('Event date is outside supported historical period')
    country = _trimmed(data, 'country', 100)
    if not _COUNTRY.fullmatch(country):
        raise ValueError('A valid country is required')
    domestic = country.casefold() in ('id', 'indonesia')
    country = 'Indonesia' if domestic else country
    province = _trimmed(data, 'province', 100)
    city = _trimmed(data, 'city', 100)
    if domestic:
        if not _REGION.fullmatch(province):
            raise ValueError('An Indonesian province is required')
        province_code = province_code_for(province)
        if not province_code:
            raise ValueError('Use a registered Indonesian province, not a city or address')
        province = province_name_for(province_code)
        if city:
            raise ValueError('Only province-level Indonesian appearances can be recorded')
    else:
        if province:
            raise ValueError('Province is only used for appearances within Indonesia')
        if city and not _REGION.fullmatch(city):
            raise ValueError('Only a city name is permitted for overseas appearances')
    source_url = _public_url(data.get('source_url'))
    title = _trimmed(data, 'source_title', 240)
    excerpt = _trimmed(data, 'evidence_excerpt', 1000)
    if len(title) < 8 or len(excerpt) < 30:
        raise ValueError('Provide a source title and a supporting public-event excerpt')
    return dict(event_date=day, country=country, province=province if domestic else '',
                city=city if not domestic else '', source_url=source_url,
                source_title=title, evidence_excerpt=excerpt)


def _latest(rows):
    result = {}
    for record in rows:
        key = str(record.candidate_id)
        if key not in result:
            result[key] = _appearance_json(record)
    return result


def candidate_appearance_action(db, profile, action, data, candidate_id):
    if action == 'candidateAppearanceBatch':
        ids = data.get('candidate_ids') if isinstance(data, dict) else None
        if not isinstance(ids, list) or not 1 <= len(ids) <= 60:
            raise ValueError('Request between 1 and 60 candidate IDs')
        if any(not str(value).isdigit() for value in ids) or len(set(map(str, ids))) != len(ids):
            raise ValueError('Invalid or repeated candidate ID')
        candidates = db.query(WatchlistItem).filter(WatchlistItem.id.in_(list(map(int, ids)))).all()
        if len(candidates) != len(ids) or any(
            c.type != 'Candidate' or c.status == 'Archived' or not allowed(profile, c)
            for c in candidates
        ):
            raise PermissionError('Candidate scope unavailable')
        records = db.query(CandidatePublicAppearance).filter(
            CandidatePublicAppearance.candidate_id.in_(list(map(int, ids))),
            CandidatePublicAppearance.status == 'VERIFIED'
        ).order_by(
            CandidatePublicAppearance.event_date.desc(),
            CandidatePublicAppearance.verified_at.desc(),
            CandidatePublicAppearance.id.desc()
        ).all()
        results = _latest(records)
        from .candidate_geographic_signals import discover_candidate_geography_batch
        signals = discover_candidate_geography_batch(db, profile, candidates, results)
        return {
            'available': True,
            'items': {str(value): results.get(str(value)) for value in ids},
            'signals': {str(value): signals.get(str(value)) for value in ids},
            'historical_only': True, 'paid_provider_called': False
        }

    candidate = _candidate(db, profile, candidate_id)
    _authorized_reviewer(profile)
    if action == 'candidateAppearanceRecord':
        values = _validate(data)
        appearance = CandidatePublicAppearance(
            candidate_id=candidate.id, **values,
            status='VERIFIED', verified_by=str(profile['id']),
            verified_at=datetime.utcnow()
        )
        db.add(appearance)
        db.commit()
        db.refresh(appearance)
        audit(db, profile, 'CandidatePublicAppearance', appearance.id,
              'OFFICER_VERIFIED_PUBLIC_APPEARANCE', {
                  'candidate_id': str(candidate.id),
                  'event_date': appearance.event_date.isoformat(),
                  'country': appearance.country,
                  'province': appearance.province,
                  'city': appearance.city,
                  'source_url': appearance.source_url,
              })
        return {'item': _appearance_json(appearance), 'paid_provider_called': False}
    if action == 'candidateAppearanceWithdraw':
        raw = data.get('appearance_id') if isinstance(data, dict) else None
        if not str(raw or '').isdigit():
            raise ValueError('Valid appearance record required')
        appearance = db.get(CandidatePublicAppearance, int(raw))
        if not appearance or appearance.candidate_id != candidate.id or appearance.status != 'VERIFIED':
            raise ValueError('Verified appearance not found for this candidate')
        if data.get('confirmed') is not True:
            raise ValueError('Explicit withdrawal confirmation required')
        reason = _trimmed(data, 'reason', 500)
        if len(reason) < 10:
            raise ValueError('Withdrawal reason must be at least ten characters')
        appearance.status = 'WITHDRAWN'
        appearance.retracted_by = str(profile['id'])
        appearance.retracted_at = datetime.utcnow()
        db.commit()
        audit(db, profile, 'CandidatePublicAppearance', appearance.id, 'PUBLIC_APPEARANCE_WITHDRAWN', {
            'candidate_id': str(candidate.id), 'reason': reason
        })
        return {'ok': True, 'paid_provider_called': False}
    raise ValueError('Unknown candidate public appearance action')
