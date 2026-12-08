import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import HTTPException
from app.auth import (
    SESSION_MAX_AGE, _session_is_current, current_user,
    hash_password, verify_password,
)
from app.models import SessionToken, User


class SessionSecurityTests(unittest.TestCase):
    def test_absolute_age_boundary_and_missing_timestamp(self):
        now=datetime(2026,12,8,12,tzinfo=timezone.utc)
        self.assertTrue(_session_is_current(now,now))
        self.assertTrue(_session_is_current((now-SESSION_MAX_AGE+timedelta(seconds=1)).replace(tzinfo=None),now))
        self.assertFalse(_session_is_current(now-SESSION_MAX_AGE,now))
        self.assertFalse(_session_is_current(now+timedelta(seconds=1),now))
        self.assertFalse(_session_is_current(None,now))

    def test_malformed_bearer_does_not_query_database(self):
        for header in (None,'Basic x','Bearer ','Bearer a b','Bearer '+('a'*129),'Bearer abc/def','Bearer abc\u00e9'):
            with self.subTest(header=header):
                db=Mock()
                with self.assertRaises(HTTPException) as err:
                    current_user(header,db)
                self.assertEqual(err.exception.status_code,401)
                db.get.assert_not_called()

    def test_expired_token_does_not_load_user(self):
        db=Mock()
        db.get.return_value=SimpleNamespace(created_at=datetime.now(timezone.utc)-timedelta(days=2),user_id=7)
        with self.assertRaises(HTTPException) as err:
            current_user('Bearer test_token',db)
        self.assertEqual(err.exception.status_code,401)
        db.get.assert_called_once_with(SessionToken,'test_token')

    def test_fresh_token_loads_existing_user(self):
        db=Mock()
        user=object()
        db.get.side_effect=[SimpleNamespace(created_at=datetime.now(timezone.utc)-timedelta(seconds=1),user_id=7),user]
        self.assertIs(current_user('Bearer test_token',db),user)
        db.get.assert_called_with(User,7)

    def test_unknown_token_or_missing_user_denied(self):
        for records in ([None],[SimpleNamespace(created_at=datetime.now(timezone.utc)-timedelta(seconds=1),user_id=7),None]):
            db=Mock()
            db.get.side_effect=records
            with self.assertRaises(HTTPException) as err:
                current_user('Bearer test_token',db)
            self.assertEqual(err.exception.status_code,401)

    def test_invalid_password_hash_fails_closed(self):
        for stored in (None,'bad','salt$','salt$'+('g'*64),'salt$'+('\u00e9'*64)):
            self.assertFalse(verify_password('test',stored))
        valid=hash_password('test')
        self.assertTrue(verify_password('test',valid))
        self.assertFalse(verify_password('wrong',valid))
