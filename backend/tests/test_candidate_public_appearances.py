"""Candidate Listening public appearance: coarse historical evidence, not live tracking."""
from datetime import date, timedelta
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.models import CandidatePublicAppearance, WatchlistItem
from app.registry import registry_action
from app.access import default_permissions

def principal(role='National Administrator', **overrides):
    perms = default_permissions(role)
    perms.update(overrides)
    return {'id':'11','name':'Test Officer','role':role,'status':'Active',
            'geographic_scope':'Nationwide','province':'',
            'permissions':perms}

def candidate_db():
    engine = create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine)
    db = Session(engine)
    db.add_all([
        WatchlistItem(id=41,name='Fictional Candidate A',type='Candidate',status='Active'),
        WatchlistItem(id=42,name='Fictional Candidate B',type='Candidate',status='Active'),
    ])
    db.commit()
    return db

def record(day, **fields):
    return {'confirmed':True,'event_date':day.isoformat(),
            'country':'Indonesia','province':'Bali','city':'',
            'source_url':'https://example.org/public-event/report',
            'source_title':'Public event coverage from regional news',
            'evidence_excerpt':'The source describes this candidate publicly attending the named event on the recorded date.',
            **fields}

def test_create_read_latest_and_officer_scope():
    db = candidate_db()
    try:
        older = date.today()-timedelta(days=9)
        newer = date.today()-timedelta(days=4)
        a = registry_action(db,principal(),'candidateAppearanceRecord',record(older), '41')
        b = registry_action(db,principal(),'candidateAppearanceRecord',record(newer,country='Malaysia',province='',city='Kuala Lumpur'),'41')
        assert a['item']['location']=='Bali'
        assert b['item']['location']=='Kuala Lumpur, Malaysia'
        assert b['item']['historical_only'] is True
        values=registry_action(db,principal('Viewer'),'candidateAppearanceBatch',{'candidate_ids':['41','42']})
        assert values['items']['41']['id']==b['item']['id']
        assert values['items']['42'] is None
        assert values['paid_provider_called'] is False
        assert values['items']['41']['event_date']==newer.isoformat()
        with pytest.raises(PermissionError):
            registry_action(db,principal('Viewer'),'candidateAppearanceRecord',record(older),'41')
        assert db.query(CandidatePublicAppearance).count()==2
    finally:
        db.close()

def test_verification_permissions_scope_and_no_guessing():
    db = candidate_db()
    try:
        day=date.today()-timedelta(days=6)
        viewer=principal('National Administrator',verify_evidence=False)
        with pytest.raises(PermissionError):
            registry_action(db,viewer,'candidateAppearanceRecord',record(day),'41')
        for payload in [
            record(date.today()),
            record(day,country='Indonesia',province='',city=''),
            record(day,country='Indonesia',province='Bali',city='Denpasar'),
            record(day,country='Indonesia',province='Jalan Mawar'),
            record(day,country='Malaysia',province='Bali',city=''),
            record(day,source_url='http://example.org/path'),
            record(day,source_url='https://localhost/foo'),
            record(day,evidence_excerpt='A post mentions Jakarta.'),
            record(day,confirmed=False),
        ]:
            with pytest.raises(ValueError):
                registry_action(db,principal(),'candidateAppearanceRecord',payload,'41')
        assert db.query(CandidatePublicAppearance).count()==0
        with pytest.raises(PermissionError):
            registry_action(db,principal(),'candidateAppearanceBatch',{'candidate_ids':['41','99']})
    finally:
        db.close()

def test_withdraw_a_record_returns_previous_verified_appearance():
    db=candidate_db()
    try:
        older=date.today()-timedelta(days=9)
        newer=date.today()-timedelta(days=4)
        a=registry_action(db,principal(),'candidateAppearanceRecord',record(older),'41')['item']
        b=registry_action(db,principal(),'candidateAppearanceRecord',record(newer,province='Jawa Barat'),'41')['item']
        with pytest.raises(ValueError):
            registry_action(db,principal(),'candidateAppearanceWithdraw',{'appearance_id':b['id'],'confirmed':True,'reason':'x'},'41')
        registry_action(db,principal(),'candidateAppearanceWithdraw',
                        {'appearance_id':b['id'],'confirmed':True,
                         'reason':'Original source was corrected'},'41')
        state=registry_action(db,principal(),'candidateAppearanceBatch',{'candidate_ids':['41']})
        assert state['items']['41']['id']==a['id']
        with pytest.raises(ValueError):
            registry_action(db,principal(),'candidateAppearanceWithdraw',
                            {'appearance_id':b['id'],'confirmed':True,
                             'reason':'Another correction'},'41')
        with pytest.raises(ValueError):
            registry_action(db,principal(),'candidateAppearanceWithdraw',
                            {'appearance_id':a['id'],'confirmed':True,
                             'reason':'Wrong candidate'},'42')
    finally:
        db.close()
