"""Offline banner storage tests: tiny validated images, no network and no paid APIs."""
import io
import unittest
from fastapi import HTTPException
from PIL import Image
from app.banner_assets import optimize_image, target


class BannerImageTests(unittest.TestCase):
    def test_recompresses_and_limits_resolution(self):
        for kind, size in (('project', (1900, 1200)), ('candidate', (1300, 1600))):
            image = Image.new('RGB', size, (244, 243, 241))
            raw = io.BytesIO()
            image.save(raw, 'PNG')
            result = optimize_image(raw.getvalue(), kind)
            with Image.open(io.BytesIO(result)) as saved:
                self.assertEqual(saved.format, 'WEBP')
                bound = (1800, 1080) if kind == 'project' else (1100, 1400)
                self.assertLessEqual(saved.width, bound[0])
                self.assertLessEqual(saved.height, bound[1])
                self.assertLessEqual(len(result), 2 * 1024 * 1024)

    def test_rejects_nonimages_and_oversized_upload(self):
        with self.assertRaises(HTTPException) as bad:
            optimize_image(b'<svg onload="alert(1)"/>', 'project')
        self.assertEqual(bad.exception.status_code, 422)
        with self.assertRaises(HTTPException) as large:
            optimize_image(b'a' * (4 * 1024 * 1024 + 1), 'candidate')
        self.assertEqual(large.exception.status_code, 413)

    def test_rejects_invalid_target_without_database_queries(self):
        with self.assertRaises(HTTPException) as missing:
            target(None, {}, 'arbitrary', 1)
        self.assertEqual(missing.exception.status_code, 404)
        with self.assertRaises(HTTPException) as bad_id:
            target(None, {}, 'candidate', 0)
        self.assertEqual(bad_id.exception.status_code, 404)
