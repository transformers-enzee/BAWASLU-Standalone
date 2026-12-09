"""Disposable SQLite proof of the proposed monitoring claim contract.

No production database, HTTP client, application routes or background worker.
The scope and authorization snapshots here are explicit synthetic test inputs,
not a replacement for real access checks or a shared provider ledger.
"""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from .candidate_identity_v13 import literal_name, valid_alias

BLOCKING=('CLAIMED','SUBMITTING','HELD')
WINDOW=86400

def permitted(actor,scope):
    return (isinstance(actor,dict) and bool(actor.get('id')) and actor.get('status')=='Active'
            and actor.get('permissions',{}).get('manage_watchlist') is True
            and actor.get('scope')==scope)

def policy_data(own,related,lookback,aliases,registered,enabled):
    if type(enabled) is not bool:raise ValueError('Explicit enabled flag required')
    if own is not None and (type(own) is not int or not 15<=own<=1440):raise ValueError('Invalid account interval')
    if related is not None and (type(related) is not int or not 60<=related<=10080):raise ValueError('Invalid related interval')
    if type(lookback) is not int or not 1<=lookback<=365:raise ValueError('Invalid lookback')
    if not isinstance(aliases,list) or len(aliases)>31 or any(not valid_alias(a) for a in aliases):
        raise ValueError('Invalid registered aliases')
    keys=list(dict.fromkeys(literal_name(a) for a in aliases))
    if not set(keys)<=set(literal_name(a) for a in registered):raise ValueError('Unregistered alias')
    if related is not None and not keys:raise ValueError('Related monitoring requires names')
    return dict(enabled=enabled,own=own,related=related,lookback=lookback,aliases=keys)

class FixtureScheduleStore:
    """Owns only a freshly created temporary file; cannot open an external DB."""
    def __init__(self,budget):
        if type(budget) is not int or budget<1:raise ValueError('Explicit fixture budget required')
        self.budget=budget
        self._directory=TemporaryDirectory(prefix='dev1-watchlist-fixture-')
        self.path=Path(self._directory.name)/'fixture.sqlite'
        with self.tx() as db:
            db.execute("""CREATE TABLE policy(candidate TEXT,revision INTEGER,scope TEXT,actor TEXT,
                payload TEXT,created INTEGER,PRIMARY KEY(candidate,revision))""")
            db.execute("""CREATE TABLE claim(id INTEGER PRIMARY KEY,candidate TEXT,revision INTEGER,
                scope TEXT,actor TEXT,kind TEXT,target TEXT,slot INTEGER,state TEXT,reserved INTEGER,
                actual INTEGER,created INTEGER,settled INTEGER,
                UNIQUE(candidate,revision,kind,target,slot),
                FOREIGN KEY(candidate,revision) REFERENCES policy(candidate,revision))""")
    def close(self):self._directory.cleanup()
    @contextmanager
    def tx(self):
        db=sqlite3.connect(self.path,timeout=10,isolation_level=None)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:db.close()
    @staticmethod
    def _latest(db,candidate):
        return db.execute('SELECT * FROM policy WHERE candidate=? ORDER BY revision DESC LIMIT 1',(candidate,)).fetchone()
    def save_policy(self,candidate,scope,actor,*,expected_revision,own,related,lookback,aliases,registered,enabled,now):
        if not permitted(actor,scope):raise PermissionError('Scope and active management permission required')
        if not candidate or not scope:raise ValueError('Candidate and scope required')
        payload=policy_data(own,related,lookback,aliases,registered,enabled)
        with self.tx() as db:
            latest=self._latest(db,candidate)
            revision=latest['revision'] if latest else 0
            if expected_revision!=revision:raise ValueError('Policy revision changed')
            if latest and latest['scope']!=scope:raise PermissionError('Scope change requires reconciliation')
            db.execute('INSERT INTO policy VALUES(?,?,?,?,?,?)',(candidate,revision+1,scope,str(actor['id']),json.dumps(payload),now))
            return revision+1
    def claim(self,candidate,scope,actor,*,revision,kind,target,registered,active,authorized_credits,now):
        """Atomically reserve one due slot; no provider submission performed."""
        if not permitted(actor,scope) or active is not True:raise PermissionError('Inactive or unauthorized candidate')
        if kind not in ('ACCOUNT','RELATED'):raise ValueError('Invalid collection kind')
        target=str(target) if kind=='ACCOUNT' else literal_name(target)
        current={str(x) if kind=='ACCOUNT' else literal_name(x) for x in registered}
        if not target or target not in current:raise ValueError('Target no longer registered')
        # Synthetic reservation numbers mirror the presently configured estimates.
        reserve=2 if kind=='ACCOUNT' else 20
        if type(authorized_credits) is not int or authorized_credits<reserve:raise PermissionError('Insufficient explicit fixture authorization')
        with self.tx() as db:
            latest=self._latest(db,candidate)
            if not latest or latest['revision']!=revision or latest['scope']!=scope or latest['actor']!=str(actor['id']):
                raise PermissionError('Policy revision or authorizing actor changed')
            policy=json.loads(latest['payload'])
            interval=policy['own'] if kind=='ACCOUNT' else policy['related']
            if not policy['enabled'] or interval is None or (kind=='RELATED' and target not in policy['aliases']):
                raise PermissionError('Target not enabled under current policy')
            if db.execute("SELECT 1 FROM claim WHERE candidate=? AND kind=? AND target=? AND state IN ('CLAIMED','SUBMITTING','HELD')",(candidate,kind,target)).fetchone():
                return {'state':'RECONCILIATION_REQUIRED'}
            slot=now//(interval*60)
            previous=db.execute('SELECT * FROM claim WHERE candidate=? AND kind=? AND target=? ORDER BY created DESC,id DESC LIMIT 1',(candidate,kind,target)).fetchone()
            if previous and (now-previous['created']<interval*60):
                return {'state':'NOT_DUE'}
            # Outstanding uncertain reservations remain counted, even after 24h.
            # Settled charges use their settlement time. This is fixture-only,
            # NOT the real shared project/provider account balance.
            spent=db.execute("""SELECT COALESCE(SUM(CASE WHEN state IN ('CLAIMED','SUBMITTING','HELD')
                   THEN MAX(reserved,COALESCE(actual,0)) ELSE COALESCE(actual,0) END),0)
                FROM claim WHERE state IN ('CLAIMED','SUBMITTING','HELD') OR settled>?""",(now-WINDOW,)).fetchone()[0]
            if spent+reserve>self.budget:return {'state':'BUDGET_PAUSED'}
            try:
                cursor=db.execute("INSERT INTO claim(candidate,revision,scope,actor,kind,target,slot,state,reserved,created) VALUES(?,?,?,?,?,?,?,'CLAIMED',?,?)",
                  (candidate,revision,scope,str(actor['id']),kind,target,slot,reserve,now))
            except sqlite3.IntegrityError:return {'state':'ALREADY_CLAIMED'}
            return {'state':'CLAIMED','claim_id':cursor.lastrowid,'reserved':reserve}
    def start(self,claim_id,actor,*,active,registered):
        """Simulated boundary before provider I/O; recheck permission and revision."""
        with self.tx() as db:
            row=db.execute('SELECT * FROM claim WHERE id=?',(claim_id,)).fetchone()
            if not row or row['state']!='CLAIMED':raise ValueError('Claim is not dispatchable')
            latest=self._latest(db,row['candidate'])
            current={str(x) if row['kind']=='ACCOUNT' else literal_name(x) for x in registered}
            allowed=(permitted(actor,row['scope']) and str(actor['id'])==row['actor'] and active is True
                     and latest['revision']==row['revision'] and row['target'] in current)
            if not allowed:
                # No simulated submission has occurred: safe to release.
                db.execute("UPDATE claim SET state='REJECTED_NO_SPEND',actual=0,settled=created WHERE id=?",(claim_id,))
                return 'REJECTED_NO_SPEND'
            db.execute("UPDATE claim SET state='SUBMITTING' WHERE id=?",(claim_id,))
            return 'SUBMITTING'
    def settle(self,claim_id,*,outcome,actual,now):
        """Only a simulated acknowledged outcome; never replay unknown attempts."""
        if outcome not in ('COMPLETED','HELD','REJECTED_NO_SPEND'):raise ValueError('Invalid outcome')
        if type(actual) is not int or actual<0 or (outcome=='REJECTED_NO_SPEND' and actual!=0):
            raise ValueError('Invalid recorded charge')
        with self.tx() as db:
            row=db.execute('SELECT * FROM claim WHERE id=?',(claim_id,)).fetchone()
            if not row or row['state']!='SUBMITTING':raise ValueError('No pending submission')
            # Preserve the actual reported spend, including unexpected overruns.
            if actual>row['reserved']:outcome='HELD'
            db.execute('UPDATE claim SET state=?,actual=?,settled=? WHERE id=?',(outcome,actual,now,claim_id))
            return outcome
