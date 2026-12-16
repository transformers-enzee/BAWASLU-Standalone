"""Candidate Intelligence paid-refresh settings, stored in the application DB.

Only a Nationwide Administrator can change these limits. This module stores
no secret credentials and defaults to disabled, with a zero call budget.
"""
import json
import os
from datetime import datetime, timezone

from .access import has
from .models import AuditEvent, CandidateIntelligenceAutoSettings, WatchlistItem

DEFAULTS = {
    'enabled': False,
    'max_calls': 0,
    'period_days': 30,
    'min_minutes': 15,
    'retry_minutes': 60,
    'ids': None,
}
PERIODS = (7, 14, 30, 90)


def runtime_available():
    """API secret and deployment read-only gate remain server-owned controls."""
    return bool(os.getenv('OPENAI_API_KEY', '').strip()) and (
        os.getenv('BAWASLU_STARTUP_READ_ONLY', '').strip().lower()
        not in ('1', 'true', 'yes')
    )


def settings(db):
    row = db.get(CandidateIntelligenceAutoSettings, 1)
    if row is None:
        return dict(DEFAULTS)
    try:
        allowed_ids = json.loads(row.candidate_ids_json or '[]')
        ids = {int(x) for x in allowed_ids} if allowed_ids else None
    except (TypeError, ValueError):
        ids = None
    days = int(row.period_days or 30)
    return {
        'enabled': row.enabled is True,
        'max_calls': max(0, min(300, int(row.max_calls_24h or 0))),
        'period_days': days if days in PERIODS else 30,
        'min_minutes': max(5, min(1440, int(row.min_refresh_minutes or 15))),
        'retry_minutes': 60,
        'ids': ids,
    }


def is_enabled(db, config=None):
    config = config or settings(db)
    return config['enabled'] and config['max_calls'] > 0 and runtime_available()


def _check_admin(profile):
    if not (profile.get('role') == 'National Administrator'
            and profile.get('geographic_scope') == 'Nationwide'
            and has(profile, 'administration')
            and has(profile, 'manage_users')):
        raise PermissionError('Nationwide administrator access required')


def _public_settings(config):
    return {
        'enabled': bool(config['enabled']),
        'max_calls_24h': int(config['max_calls']),
        'period_days': int(config['period_days']),
        'min_refresh_minutes': int(config['min_minutes']),
        'candidate_ids': sorted(config['ids']) if config['ids'] is not None else [],
        'api_key_configured': bool(os.getenv('OPENAI_API_KEY', '').strip()),
        'runtime_available': runtime_available(),
        'active': bool(config['enabled'] and config['max_calls'] > 0
                       and runtime_available()),
    }


def action(db, profile, name, data):
    _check_admin(profile)
    if name == 'candidateIntelligenceAutoSettingsGet':
        return {'settings': _public_settings(settings(db)), 'paid_provider_called': False}
    if name != 'candidateIntelligenceAutoSettingsSave':
        raise ValueError('Invalid Candidate Intelligence settings action')
    if not isinstance(data, dict):
        raise ValueError('Invalid settings payload')
    on = data.get('enabled')
    cap = data.get('max_calls_24h')
    days = data.get('period_days')
    interval = data.get('min_refresh_minutes')
    ids = data.get('candidate_ids')
    if type(on) is not bool:
        raise ValueError('Enable or disable automatic updates')
    if type(cap) is not int or cap < 0 or cap > 300:
        raise ValueError('API call limit must be a whole number from 0 to 300')
    if type(days) is not int or days not in PERIODS:
        raise ValueError('Reporting period must be 7, 14, 30 or 90 days')
    if type(interval) is not int or not 5 <= interval <= 1440:
        raise ValueError('Refresh interval must be 5 to 1440 minutes')
    if (not isinstance(ids, list) or len(ids) > 50 or any(
            type(x) is not int or x <= 0 for x in ids) or len(set(ids)) != len(ids)):
        raise ValueError('Candidate selections must be distinct registered candidate IDs')
    if ids:
        found = {row[0] for row in db.query(WatchlistItem.id).filter(
            WatchlistItem.id.in_(ids),
            WatchlistItem.type == 'Candidate',
            WatchlistItem.status == 'Active').all()}
        if found != set(ids):
            raise ValueError('At least one selected candidate is not active')
    if on:
        if cap == 0:
            raise ValueError('Set a positive daily API-call limit before enabling')
        if data.get('confirm_paid_api') is not True:
            raise ValueError('Explicit confirmation is required to enable paid AI calls')
        if not runtime_available():
            raise ValueError('API key missing or deployment is read-only; cannot enable auto refresh')
    row = db.get(CandidateIntelligenceAutoSettings, 1)
    if row is None:
        row = CandidateIntelligenceAutoSettings(id=1)
        db.add(row)
    row.enabled = on
    row.max_calls_24h = cap
    row.period_days = days
    row.min_refresh_minutes = interval
    row.candidate_ids_json = json.dumps(sorted(ids))
    row.updated_by = str(profile.get('id', ''))
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(AuditEvent(
        subject_type='CandidateIntelligenceAutoSettings',
        subject_id='1',
        action='CANDIDATE_INTELLIGENCE_AUTO_SETTINGS_UPDATED',
        actor_id=str(profile.get('id', '')),
        actor_name=str(profile.get('name', '')),
        changes_json=json.dumps({
            'enabled': on, 'max_calls_24h': cap, 'period_days': days,
            'min_refresh_minutes': interval, 'candidate_ids': sorted(ids),
        }, separators=(',', ':')),
        occurred_at=datetime.now(timezone.utc).isoformat(),
    ))
    db.commit()
    return {'settings': _public_settings(settings(db)), 'paid_provider_called': False}
