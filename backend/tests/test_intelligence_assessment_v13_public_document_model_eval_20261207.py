import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.assessment_public_document_benchmark_20261207 import load_cases
from app.assessment_public_document_model_eval_20261207 import (
    build_request,preview,run_paid,parse_response,OUTPUT_LIMIT
)

def fake_response(split="validation",usage=True):
    cases=[c for c in load_cases()["cases"] if c["split"]==split]
    p={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in cases}
    out={"model":"gpt-4o-mini","choices":[{"finish_reason":"stop","message":{"content":json.dumps({"predictions":p})}}]}
    if usage:out["usage"]={"prompt_tokens":410,"completion_tokens":180}
    return out

class PublicDocumentModelEvalTests(unittest.TestCase):
    def test_preview_and_prompt_no_gold(self):
        req,meta=build_request("validation","gpt-4o-mini")
        self.assertEqual(meta["case_count"],6)
        cases=json.loads(req["messages"][1]["content"])["cases"]
        self.assertTrue(all(set(c)=={"id","field","text"} for c in cases))
        self.assertEqual(req["max_tokens"],OUTPUT_LIMIT)
        self.assertTrue(req["response_format"]["json_schema"]["strict"])
        self.assertEqual(preview("validation","gpt-4o-mini")["actual_provider_requests"],0)
        with self.assertRaises(ValueError):build_request("holdout","gpt-4o-mini")
        with self.assertRaises(ValueError):build_request("validation","unapproved-model")

    def test_explicit_opt_in_and_durable_receipt(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"}):
            ledger=Path(tmp)/"budget.sqlite3"
            calls=[]
            def send(req,key):
                calls.append(req)
                with sqlite3.connect(ledger) as db:
                    self.assertEqual(db.execute("SELECT status FROM attempts").fetchone()[0],"RESERVED")
                return fake_response()
            with self.assertRaises(PermissionError):
                run_paid(split="validation",model="gpt-4o-mini",ledger=ledger,sender=send)
            self.assertFalse(ledger.exists())
            r=run_paid(split="validation",model="gpt-4o-mini",ledger=ledger,confirm=True,sender=send)
            self.assertEqual(len(calls),1)
            self.assertEqual(r["score"]["correct"],6)
            self.assertEqual(r["token_usage"]["input_tokens"],410)
            self.assertEqual(r["token_usage"]["output_tokens"],180)
            self.assertFalse(r["real_world_accuracy_measured"])
            with sqlite3.connect(ledger) as db:
                self.assertEqual(db.execute("SELECT status,input_tokens,output_tokens FROM attempts").fetchone(),("COMPLETED",410,180))

    def test_failed_call_keeps_reservation_and_cap(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"}):
            ledger=Path(tmp)/"budget.sqlite3";calls=[]
            def send(req,key):
                calls.append(req)
                raise OSError("mock failure")
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    run_paid(split="validation",model="gpt-4o-mini",ledger=ledger,confirm=True,sender=send)
            with self.assertRaises(PermissionError):
                run_paid(split="validation",model="gpt-4o-mini",ledger=ledger,confirm=True,sender=send)
            self.assertEqual(len(calls),2)
            with sqlite3.connect(ledger) as db:
                self.assertEqual(db.execute("SELECT status FROM attempts").fetchall(),[("FAILED_OR_UNCERTAIN",),("FAILED_OR_UNCERTAIN",)])

    def test_response_rejects_truncation_and_duplicate_members(self):
        raw=fake_response()
        raw["choices"][0]["finish_reason"]="length"
        with self.assertRaises(ValueError):parse_response(raw,"validation")
        raw=fake_response()
        raw["choices"][0]["message"]["content"]='{"predictions":{},"predictions":{}}'
        with self.assertRaises(ValueError):parse_response(raw,"validation")
        raw=fake_response()
        raw["choices"][0]["message"]["content"]='{"predictions":{}}'
        with self.assertRaises(ValueError):parse_response(raw,"validation")

    def test_unreported_usage_is_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"}):
            r=run_paid(split="validation",model="gpt-4o-mini",ledger=Path(tmp)/"budget.sqlite3",
                confirm=True,sender=lambda req,key:fake_response(usage=False))
            self.assertIsNone(r["token_usage"]["input_tokens"])
            self.assertIsNone(r["token_usage"]["output_tokens"])
            self.assertFalse(r["token_usage"]["usage_reported"])
