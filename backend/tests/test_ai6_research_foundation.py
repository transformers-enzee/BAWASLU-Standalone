"""Offline AI6 public research boundary tests; no paid calls or database."""
import unittest
from unittest.mock import Mock
from app.ai6.research import collect_public


def source(sid, kind="PUBLIC_REPORT", status="READ", excerpt="Read evidence"):
    return {"id": sid, "type": kind, "read_status": status, "excerpt": excerpt}


class PublicResearchTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock(return_value={"status": "READ_SOURCES_AVAILABLE", "sources": [
            source("WEB-1"), source("WEB-1"), source("WEB-2", status="SNIPPET_ONLY"),
            source("INT-1", kind="SAVED_REPORT"), source("WEB-3", excerpt=" ")]})
        self.guard = Mock(return_value=True)

    def collect(self, query="Public election laws", **overrides):
        params = dict(as_of="2026-11-30", key="test-key", model="test-model",
                      base="https://example.invalid", provider=self.provider,
                      public_guard=self.guard)
        params.update(overrides)
        return collect_public(query, **params)

    def test_public_default_only_read_evidence(self):
        result = self.collect()
        self.assertEqual([r["id"] for r in result["sources"]], ["WEB-1"])
        self.assertEqual(result["read_count"], 1)
        self.provider.assert_called_once_with("Public election laws", "test-key", "test-model",
                                             "https://example.invalid", "2026-11-30")

    def test_private_context_blocks_before_guard_and_provider(self):
        self.assertEqual(self.collect(private_context=True)["status"], "PUBLIC_QUERY_BLOCKED")
        self.guard.assert_not_called()
        self.provider.assert_not_called()

    def test_disabled_missing_invalid_and_unconfigured(self):
        for query, opts, status in [("Public", {"enabled": False}, "NOT_SELECTED"),
                (None, {}, "PUBLIC_QUERY_NOT_PROVIDED"), (" ", {}, "INVALID_PUBLIC_QUERY"),
                ("x" * 3201, {}, "INVALID_PUBLIC_QUERY"), ("Public", {"key": ""}, "SEARCH_NOT_CONFIGURED")]:
            with self.subTest(status=status):
                self.assertEqual(self.collect(query, **opts)["status"], status)
        self.provider.assert_not_called()

    def test_legacy_guard_blocks(self):
        self.guard.return_value = False
        self.assertEqual(self.collect()["status"], "PUBLIC_QUERY_BLOCKED")
        self.provider.assert_not_called()

    def test_provider_failure_is_redacted(self):
        self.provider.side_effect = RuntimeError("secret credential")
        result = self.collect()
        self.assertEqual(result["status"], "SEARCH_FAILED")
        self.assertNotIn("secret credential", str(result))

    def test_malformed_response_and_no_readable_sources(self):
        self.provider.return_value = None
        self.assertEqual(self.collect()["status"], "INVALID_PROVIDER_RESPONSE")
        self.provider.return_value = {"status": "READ_SOURCES_AVAILABLE", "sources": [source("WEB-2", status="SNIPPET_ONLY")]}
        result = self.collect()
        self.assertEqual(result["status"], "NO_READABLE_PAGES")
        self.assertEqual(result["sources"], [])


if __name__ == "__main__":
    unittest.main()
