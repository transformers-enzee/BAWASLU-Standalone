"""Minimal compatibility fence for services without Dev1 candidate project support.

Copy this small module independently, not the entire Dev1 feature. No ORM model
dependencies, feature flag, provider, migration or write. Apply at each legacy
configuration/collection entrypoint and again in the worker before provider IO.
It deliberately blocks retired as well as current association rows. Absence of
the additive table is supported for pre-provisioning deployments; query errors
propagate (fail closed) rather than being interpreted as absence.
"""
from sqlalchemy import inspect, text

TABLE='dev1_candidate_projects'

def linked_project_exists(db,campaign_id):
    if campaign_id is None:return False
    value=str(campaign_id)
    if not value.isascii() or not value.isdigit() or not 1<=int(value)<=2147483647:
        raise ValueError('Valid campaign ID required')
    if not inspect(db.connection()).has_table(TABLE):return False
    return db.execute(text('SELECT 1 FROM dev1_candidate_projects WHERE campaign_id=:id LIMIT 1'),
                      {'id':int(value)}).scalar() is not None

def reject_linked_project(db,campaign_id):
    if linked_project_exists(db,campaign_id):
        raise ValueError('Candidate Monitoring Project is managed through the compatible Watchlist workflow')
