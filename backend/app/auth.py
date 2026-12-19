import hashlib, hmac, secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session
from .db import get_db
from .models import User, SessionToken
from .live_demo import TOKEN_PREFIX, DEMO_EMAIL, DEMO_USER_ID, DEMO_REQUEST, valid_demo_token

# Absolute lifetime, not extended by requests. Existing database timestamps
# are naive UTC; aware timestamps are normalized before comparison.
SESSION_MAX_AGE = timedelta(hours=24)

def hash_password(password:str)->str:
    salt=secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 200_000).hex()
    return f'{salt}${digest}'

def verify_password(password:str, stored:str)->bool:
    if not isinstance(stored,str):
        return False
    try:
        salt,digest=stored.split('$',1)
    except ValueError:
        return False
    if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):
        return False
    actual=hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 200_000).hex()
    return hmac.compare_digest(actual,digest)

def create_session(db:Session,user:User)->str:
    now=datetime.now(timezone.utc).replace(tzinfo=None)
    # Remove only this account's expired credentials on successful sign-in.
    # Keep valid sessions and all other accounts' records unchanged.
    db.query(SessionToken).filter(
        SessionToken.user_id==user.id,
        SessionToken.created_at<=now-SESSION_MAX_AGE,
    ).delete(synchronize_session=False)
    token=secrets.token_urlsafe(40)
    db.add(SessionToken(token=token,user_id=user.id,created_at=now))
    db.commit()
    return token

def _session_is_current(created_at, now):
    if not isinstance(created_at,datetime):
        return False
    if created_at.tzinfo is None:
        created_at=created_at.replace(tzinfo=timezone.utc)
    age=now-created_at
    return timedelta(0)<=age<SESSION_MAX_AGE

def current_user(authorization:str|None=Header(default=None), db:Session=Depends(get_db))->User:
    if not isinstance(authorization,str) or not authorization.startswith('Bearer '):
        raise HTTPException(401,'Unauthorized')
    token=authorization.split(' ',1)[1]
    if token.startswith(TOKEN_PREFIX):
        if not DEMO_REQUEST.get() or not valid_demo_token(token): raise HTTPException(401,'Unauthorized demo session')
        user=User(id=DEMO_USER_ID,email=DEMO_EMAIL,full_name='BAWASLU Demo Viewer',platform_admin=False,password_hash='')
        user._live_demo=True
        return user
    if not token or len(token)>128 or any(not (c.isascii() and (c.isalnum() or c in '-_')) for c in token):
        raise HTTPException(401,'Unauthorized')
    s=db.get(SessionToken,token)
    if not s or not _session_is_current(s.created_at,datetime.now(timezone.utc)):
        raise HTTPException(401,'Unauthorized')
    user=db.get(User,s.user_id)
    if not user: raise HTTPException(401,'Unauthorized')
    return user
