"""Transitional compatibility fence for older shared database writers.

This release cannot manage Candidate Listening plans. Keep linked plans out
of ordinary Project listings and reject their mutation/collection paths.
No DDL, feature activation, provider call or candidate-specific engine.
"""
from sqlalchemy import inspect,text

TABLE='dev1_candidate_projects'
MESSAGE='Candidate Listening plan requires the compatible Watchlist application'

def linked_ids(db):
    if not inspect(db.connection()).has_table(TABLE):return set()
    return {row[0] for row in db.execute(text('SELECT campaign_id FROM dev1_candidate_projects'))}

def linked_campaign(db,campaign_id):
    if campaign_id is None:return False
    if not inspect(db.connection()).has_table(TABLE):return False
    return db.execute(text('SELECT 1 FROM dev1_candidate_projects WHERE campaign_id=:id'),{'id':int(campaign_id)}).first() is not None

def reject_linked_campaign(db,campaign_id):
    if linked_campaign(db,campaign_id):raise ValueError(MESSAGE)

def reject_linked_candidate_edit(db,watchlist_id):
    if not inspect(db.connection()).has_table(TABLE):return
    if db.execute(text('SELECT 1 FROM dev1_candidate_projects WHERE watchlist_id=:id AND retired_at IS NULL'),{'id':int(watchlist_id)}).first():
        raise ValueError('Manage linked candidate settings in the compatible Watchlist application')
