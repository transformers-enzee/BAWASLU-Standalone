"""CSV download exports every authorized captured post without the page cap.

Isolated SQLite: no paid calls, no migrations, no external services.
"""
import csv
import io
import json
import os
from types import SimpleNamespace

os.environ['DATABASE_URL']='sqlite:///:memory:'
import fastapi.responses
import pytest
from fastapi import HTTPException

from app.db import Base, engine, SessionLocal
from app.models import User,AccessGrant,SocialListeningRun,SocialListeningResult,CampaignEvidence
from app.officer_sentiment import OfficerSentimentCorrection  # noqa: F401
from app.auth import hash_password
from app.access import default_permissions,profile
from app.socialcrawl import social_listening_action
from app.main import export_campaign_evidence_csv


def setup_function():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def account(db,name,role='National Administrator',scope='Nationwide',province=''):
    user=User(email=name+'@csv-qa.test',full_name=name,password_hash=hash_password('qa'))
    db.add(user);db.flush()
    db.add(AccessGrant(user_id=user.id,access_role=role,geographic_scope=scope,
                       province=province,status='Active',
                       permissions_json=json.dumps(default_permissions(role))))
    db.commit()
    return user,profile(db,user)


def campaign(db,p):
    return int(social_listening_action(db,p,'createCampaign',
        {'name':'CSV QA','primary_keywords':['pemilu'],
         'platforms':['facebook']})['campaign']['id'])


def rows(db,campaign_id,count,province='',account_only=False):
    run=SocialListeningRun(query_json=json.dumps({'province':province}) if province else '{}',
                           credits_used=0)
    db.add(run);db.flush()
    for i in range(count):
        result=SocialListeningResult(
            run_id=run.id,platform='facebook',content_type='Post',
            published_at='2026-12-17',author_name='Saved author',
            text_content='=HYPERLINK("https://bad.example","unsafe")' if i==0 else f'Post {i}',
            canonical_url=f'https://example.org/post/{run.id}/{i}',engagement_json='{}',
            raw_payload_json='{"large":"'+('x'*15000)+'"}')
        db.add(result);db.flush()
        db.add(CampaignEvidence(campaign_id=campaign_id,result_id=result.id,
            match_method='WATCHLIST_ACCOUNT' if account_only else 'KEYWORD'))
    db.commit()


def downloaded(monkeypatch,db,actor,cid):
    # Consume streaming generators synchronously in the single SQLite test
    # thread. Production uses FastAPI's standard StreamingResponse.
    def response(stream,**kwargs):
        return SimpleNamespace(stream=stream,**kwargs)
    monkeypatch.setattr(fastapi.responses,'StreamingResponse',response)
    result=export_campaign_evidence_csv(cid,user=actor,db=db)
    text=''.join(result.stream)
    assert text.startswith('\ufeff')
    assert 'no-store' in result.headers['Cache-Control']
    return list(csv.DictReader(io.StringIO(text.lstrip('\ufeff'))))


def test_all_225_post_rows_are_exported_not_just_first_200(monkeypatch):
    db=SessionLocal()
    user,p=account(db,'csvAll')
    cid=campaign(db,p)
    rows(db,cid,225)
    records=downloaded(monkeypatch,db,user,cid)
    assert len(records)==225
    assert len({r['id'] for r in records})==225
    assert records[0]['text_content'].startswith("'=HYPERLINK(")
    assert all(r['canonical_url'].startswith('https://example.org/post/') for r in records)
    assert all('raw_payload_json' not in record for record in records)
    db.close()


def test_regional_scope_and_watchlist_own_posts_are_excluded(monkeypatch):
    db=SessionLocal()
    admin,ap=account(db,'csvAdmin')
    bali,bp=account(db,'csvBali','Provincial Analyst','Province','Bali')
    cid=campaign(db,bp)
    rows(db,cid,2,province='Bali')
    rows(db,cid,2,province='')
    rows(db,cid,3,province='Bali',account_only=True)
    result=downloaded(monkeypatch,db,bali,cid)
    assert len(result)==2
    assert all(r['platform']=='facebook' for r in result)
    assert len(downloaded(monkeypatch,db,admin,cid))==4
    db.close()


def test_unavailable_campaign_cannot_be_exported(monkeypatch):
    db=SessionLocal()
    user,p=account(db,'csvDeny')
    with pytest.raises(HTTPException) as result:
        export_campaign_evidence_csv(98765,user=user,db=db)
    assert result.value.status_code==404
    db.close()
