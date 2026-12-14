"""Regression for provider configuration fallbacks. No network."""
import os
import unittest
from unittest import mock

from app import ai_provider_config as cfg


class BaseUrlTests(unittest.TestCase):
    def test_placeholder_falls_back_to_default(self):
        with mock.patch.dict(os.environ, {"OPENAI_BASE_URL": "placeholder1"}, clear=False):
            self.assertEqual(cfg.base_url(), cfg.DEFAULT_BASE_URL)

    def test_unset_falls_back_to_default(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(cfg.base_url(), cfg.DEFAULT_BASE_URL)

    def test_real_url_kept_without_trailing_slash(self):
        with mock.patch.dict(os.environ, {"OPENAI_BASE_URL": "https://api.openai.com/v1/"}, clear=False):
            self.assertEqual(cfg.base_url(), "https://api.openai.com/v1")

    def test_bare_host_is_upgraded(self):
        with mock.patch.dict(os.environ, {"OPENAI_BASE_URL": "gateway.example.com/v1"}, clear=False):
            self.assertEqual(cfg.base_url(), "https://gateway.example.com/v1")


class ModelTests(unittest.TestCase):
    def test_placeholder_falls_back(self):
        with mock.patch.dict(os.environ, {"OPENAI_MODEL": "placeholder1"}, clear=False):
            self.assertEqual(cfg.model(), cfg.DEFAULT_MODEL)

    def test_real_model_kept(self):
        with mock.patch.dict(os.environ, {"OPENAI_MODEL": "gpt-5.1"}, clear=False):
            self.assertEqual(cfg.model(), "gpt-5.1")

    def test_other_env_name_respected(self):
        with mock.patch.dict(os.environ, {"BAWASLU_RELEVANCE_MODEL": "gpt-4o-mini"}, clear=False):
            self.assertEqual(cfg.model("BAWASLU_RELEVANCE_MODEL"), "gpt-4o-mini")


class OutputTokenTests(unittest.TestCase):
    def test_default_ceiling(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(cfg.max_output_tokens(), cfg.DEFAULT_MAX_OUTPUT_TOKENS)

    def test_override(self):
        with mock.patch.dict(os.environ, {"BAWASLU_AI_MAX_OUTPUT_TOKENS": "8000"}, clear=False):
            self.assertEqual(cfg.max_output_tokens(), 8000)

    def test_invalid_uses_default(self):
        with mock.patch.dict(os.environ, {"BAWASLU_AI_MAX_OUTPUT_TOKENS": "lots"}, clear=False):
            self.assertEqual(cfg.max_output_tokens(), cfg.DEFAULT_MAX_OUTPUT_TOKENS)


class SeedTests(unittest.TestCase):
    def test_default_seed(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(cfg.seed(), cfg.DEFAULT_SEED)

    def test_override(self):
        with mock.patch.dict(os.environ, {"BAWASLU_AI_SEED": "42"}, clear=False):
            self.assertEqual(cfg.seed(), 42)

    def test_invalid_uses_default(self):
        with mock.patch.dict(os.environ, {"BAWASLU_AI_SEED": "abc"}, clear=False):
            self.assertEqual(cfg.seed(), cfg.DEFAULT_SEED)


if __name__ == "__main__":
    unittest.main()
