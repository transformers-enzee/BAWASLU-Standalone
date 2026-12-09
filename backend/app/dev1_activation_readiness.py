"""Dev1 read-only activation diagnostics. No automatic approval, DDL or provider calls."""
import os
from sqlalchemy import text
from .access import has

TABLES=('dev1_v13_assessment_runs','dev1_v13_incident_edges','dev1_watchlist_policy_revisions',
        'dev1_watchlist_alias_decisions','dev1_candidate_projects')
CLIENT_ROLES=('anon','authenticated','service_role')
FLAGS=('BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED','BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED',
       'BAWASLU_DEV1_APPROVED_ACCOUNT_WORKER_ENABLED','BAWASLU_DEV1_ALIAS_REVIEW_ENABLED',
       'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED','BAWASLU_DEV1_WATCHLIST_ASSESSMENT_EXECUTION_ENABLED')

def activation_readiness(db,actor):
    if actor.get('role')!='National Administrator' or actor.get('geographic_scope')!='Nationwide' or not has(actor,'administration') or not has(actor,'view_intelligence'):
        raise PermissionError('National administrator required')
    flags={name:os.getenv(name,'false').strip().lower()=='true' for name in FLAGS}
    result={'contract':'BAWASLU_DEV1_ACTIVATION_READINESS_V1','state':'COORDINATED_ACTIVATION_REQUIRED',
            'flags':flags,'provider_configured':{'socialcrawl':bool(os.getenv('SOCIALCRAWL_API_KEY','').strip()),
                'ai':bool(os.getenv('OPENAI_API_KEY','').strip() and os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip())},
            'tables':[],'provisioned_count':0,'expected_count':len(TABLES),'catalog_checks_passed':False,
            'shared_writer_compatibility_verified':False,'migration_approval_verified':False,
            'live_provider_compatibility_verified':False,'activation_authorized':False,
            'paid_provider_called':False,'database_modified':False,'publication_authorized':False}
    if db.get_bind().dialect.name!='postgresql':
        result['state']='POSTGRESQL_REQUIRED';return result
    privileges='SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER'
    for name in TABLES:
        row=db.execute(text("""SELECT c.oid,c.relrowsecurity,c.relkind,
              has_table_privilege(current_user,c.oid,'SELECT') AS backend_select,
              has_table_privilege(current_user,c.oid,'INSERT') AS backend_insert,
              has_table_privilege(current_user,c.oid,'UPDATE') AS backend_update,
              EXISTS(SELECT 1 FROM aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a
                 WHERE a.grantee=0) AS public_acl
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relname=:name AND c.relkind IN ('r','p')"""),
            {'name':name}).mappings().first()
        entry={'table':name,'present':bool(row),'rls_enabled':False,'client_role_checks':{},
               'backend_table_grants_present':False,'public_table_grant_detected':None,'catalog_check_passed':False}
        if row:
            result['provisioned_count']+=1
            entry.update(rls_enabled=bool(row['relrowsecurity']),
                backend_table_grants_present=all(row[k] for k in ('backend_select','backend_insert','backend_update')),
                public_table_grant_detected=bool(row['public_acl']))
            for role in CLIENT_ROLES:
                found=db.execute(text("""SELECT
                    has_table_privilege(r.oid,CAST(:oid AS oid),:privileges)
                    OR has_any_column_privilege(r.oid,CAST(:oid AS oid),'SELECT, INSERT, UPDATE, REFERENCES') AS has_access
                    FROM pg_roles r WHERE r.rolname=:role"""),
                    {'oid':row['oid'],'role':role,'privileges':privileges}).mappings().first()
                entry['client_role_checks'][role]='GRANT_DETECTED' if found and found['has_access'] else 'NO_GRANT_DETECTED' if found else 'ROLE_NOT_FOUND'
            entry['catalog_check_passed']=entry['rls_enabled'] and entry['backend_table_grants_present'] and not entry['public_table_grant_detected'] and all(v=='NO_GRANT_DETECTED' for v in entry['client_role_checks'].values())
        result['tables'].append(entry)
    result['catalog_checks_passed']=all(t['catalog_check_passed'] for t in result['tables'])
    result['state']='EXTERNAL_COORDINATION_REQUIRED' if result['catalog_checks_passed'] else 'STORAGE_REVIEW_REQUIRED'
    # A catalog check is not a complete policy/constraint/RLS execution proof,
    # nor proof of other services' database targets. Never unlock features here.
    return result
