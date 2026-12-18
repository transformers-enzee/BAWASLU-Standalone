"""Offline banner storage tests: tiny validated images, no network and no paid APIs."""
import io
import socket
import unittest
from unittest.mock import patch, MagicMock
from fastapi import HTTPException
from PIL import Image
from app.banner_assets import (MAX_INPUT, optimize_image, target, public_read_storage_base,
    list_banners, _pinned_remote_url, fetch_public_image, import_banner_url, RemoteImageRequest)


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


class RemoteImageImportTests(unittest.TestCase):
    def test_rejects_local_ip_and_non_https_before_dns(self):
        unsafe = (
            'http://images.example.com/a.png',
            'https://127.0.0.1/a.png',
            'https://[::1]/a.png',
            'https://localhost/a.png',
            'https://image.local/a.png',
            'https://user:pass@images.example.com/a.png',
            'https://images.example.com:8443/a.png',
            'https://images.example.com/a.png#fragment',
            'https://169.254.169.254/latest/meta-data/',
        )
        with patch('app.banner_assets.socket.getaddrinfo') as resolver:
            for url in unsafe:
                with self.subTest(url=url), self.assertRaises(HTTPException):
                    _pinned_remote_url(url)
            resolver.assert_not_called()

    def test_rejects_any_private_ip_from_dns(self):
        answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 443)),
                   (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('10.0.0.1', 443))]
        with patch('app.banner_assets.socket.getaddrinfo', return_value=answers):
            with self.assertRaises(HTTPException) as denied:
                _pinned_remote_url('https://images.example.com/test.jpg')
            self.assertEqual(denied.exception.status_code, 422)

    def test_connects_to_validated_ip_with_host_and_tls_sni(self):
        dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 443))]
        png = io.BytesIO()
        Image.new('RGB', (2, 2), (20, 30, 40)).save(png, 'PNG')
        response = MagicMock()
        response.status_code = 200
        response.headers = {'content-type': 'image/png', 'content-length': str(len(png.getvalue()))}
        response.iter_bytes.return_value = [png.getvalue()]
        stream = MagicMock()
        stream.__enter__.return_value = response
        client = MagicMock()
        client.stream.return_value = stream
        factory = MagicMock()
        factory.return_value.__enter__.return_value = client
        with patch('app.banner_assets.socket.getaddrinfo', return_value=dns), patch(
            'app.banner_assets.httpx.Client', factory
        ):
            data = fetch_public_image('https://images.example.com/portrait.png?v=1')
        self.assertEqual(data, png.getvalue())
        args, kwargs = client.stream.call_args
        self.assertEqual(args[0], 'GET')
        self.assertEqual(args[1], 'https://8.8.8.8/portrait.png?v=1')
        self.assertEqual(kwargs['headers']['Host'], 'images.example.com')
        self.assertEqual(kwargs['extensions']['sni_hostname'], 'images.example.com')
        self.assertFalse(factory.call_args.kwargs['follow_redirects'])
        self.assertFalse(factory.call_args.kwargs['trust_env'])
        self.assertIn('BAWASLU-Standalone-ImageImport', kwargs['headers']['User-Agent'])

    def test_rejects_redirects_wrong_mime_and_large_stream(self):
        dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.4.4', 443))]
        response = MagicMock()
        stream = MagicMock()
        stream.__enter__.return_value = response
        client = MagicMock()
        client.stream.return_value = stream
        factory = MagicMock()
        factory.return_value.__enter__.return_value = client
        with patch('app.banner_assets.socket.getaddrinfo', return_value=dns), patch(
            'app.banner_assets.httpx.Client', factory
        ):
            cases = [
                (404, {'content-type': 'image/jpeg'}, [], 422),
                (200, {'content-type': 'text/html'}, [b'<html />'], 415),
                (200, {'content-type': 'image/jpeg'}, [b'x' * (MAX_INPUT + 1)], 413),
                (200, {'content-type': 'image/jpeg', 'content-length': str(MAX_INPUT + 1)}, [], 413),
            ]
            for code, headers, chunks, expected in cases:
                response.status_code, response.headers = code, headers
                response.iter_bytes.return_value = chunks
                with self.subTest(code=code, headers=headers), self.assertRaises(HTTPException) as rejected:
                    fetch_public_image('https://images.example.com/example.jpg')
                self.assertEqual(rejected.exception.status_code, expected)


class UrlImportAuthorizationTests(unittest.TestCase):
    def test_denied_entity_does_not_fetch_remote_url_or_touch_storage(self):
        payload = RemoteImageRequest(url='https://images.example.com/portrait.jpg')
        with patch('app.banner_assets.profile', return_value={}), patch(
            'app.banner_assets.target', side_effect=HTTPException(403, 'Denied')
        ), patch('app.banner_assets.fetch_public_image') as remote, patch(
            'app.banner_assets.storage_config'
        ) as storage:
            with self.assertRaises(HTTPException) as denied:
                import_banner_url('candidate', 1, payload, user=MagicMock(), db=MagicMock())
            self.assertEqual(denied.exception.status_code, 403)
            remote.assert_not_called()
            storage.assert_not_called()


class ImageUrlRedirectTests(unittest.TestCase):
    def test_follow_public_https_redirect_with_fresh_dns_pinning(self):
        dns = [
            [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 443))],
            [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.4.4', 443))],
        ]
        redirect = MagicMock()
        redirect.status_code = 301
        redirect.headers = {'location': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/5/55/portrait.jpg/250px-portrait.jpg'}
        ok = MagicMock()
        ok.status_code = 200
        ok.headers = {'content-type': 'image/jpeg', 'content-length': '3'}
        ok.iter_bytes.return_value = [b'jpg']
        redirect_context = MagicMock()
        redirect_context.__enter__.return_value = redirect
        ok_context = MagicMock()
        ok_context.__enter__.return_value = ok
        client = MagicMock()
        client.stream.side_effect = [redirect_context, ok_context]
        factory = MagicMock()
        factory.return_value.__enter__.return_value = client
        with patch('app.banner_assets.socket.getaddrinfo', side_effect=dns) as resolver, patch(
            'app.banner_assets.httpx.Client', factory
        ):
            data = fetch_public_image('https://upload.wikimedia.org/wikipedia/commons/thumb/5/55/portrait.jpg/250px-portrait.jpg')
        self.assertEqual(data, b'jpg')
        self.assertEqual(resolver.call_count, 2)
        self.assertEqual(client.stream.call_args_list[0].kwargs['headers']['Host'], 'upload.wikimedia.org')
        self.assertEqual(client.stream.call_args_list[1].kwargs['headers']['Host'], 'thumb.wikimedia.org')
        self.assertIn('User-Agent', client.stream.call_args_list[0].kwargs['headers'])
        self.assertEqual(client.stream.call_args_list[1].kwargs['extensions']['sni_hostname'], 'thumb.wikimedia.org')

    def test_reject_redirect_to_internal_network_and_http(self):
        dns = [[(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 443))]]
        for location in ('http://images.example.com/portrait.jpg', 'https://127.0.0.1/admin',
                         'https://10.0.0.1/internal', 'https://localhost/metadata'):
            redirect = MagicMock()
            redirect.status_code = 302
            redirect.headers = {'location': location}
            redirect_context = MagicMock()
            redirect_context.__enter__.return_value = redirect
            client = MagicMock()
            client.stream.return_value = redirect_context
            factory = MagicMock()
            factory.return_value.__enter__.return_value = client
            with patch('app.banner_assets.socket.getaddrinfo', side_effect=dns), patch(
                'app.banner_assets.httpx.Client', factory
            ):
                with self.subTest(location=location), self.assertRaises(HTTPException) as denied:
                    fetch_public_image('https://images.example.com/portrait.jpg')
                self.assertEqual(denied.exception.status_code, 422)
                self.assertEqual(client.stream.call_count, 1)

    def test_reports_upstream_http_code(self):
        dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 443))]
        for code, phrase in ((403, 'HTTP 403'), (404, 'HTTP 404'), (429, 'HTTP 429')):
            response = MagicMock()
            response.status_code = code
            response.headers = {}
            cm = MagicMock()
            cm.__enter__.return_value = response
            client = MagicMock()
            client.stream.return_value = cm
            factory = MagicMock()
            factory.return_value.__enter__.return_value = client
            with patch('app.banner_assets.socket.getaddrinfo', return_value=dns), patch(
                'app.banner_assets.httpx.Client', factory
            ):
                with self.subTest(code=code), self.assertRaises(HTTPException) as failed:
                    fetch_public_image('https://images.example.com/portrait.jpg')
                self.assertIn(phrase, failed.exception.detail)


class PublicBannerReadTests(unittest.TestCase):
    def test_original_bawaslu_images_read_without_service_key(self):
        """Public images are served from the connected BAWASLU DB, not a secret."""
        url = ('postgresql+psycopg://postgres.bsekqkhgyjedcmptjnag:pw@'
               'aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres')
        with patch('app.db.DATABASE_URL', url), patch.dict('os.environ',
             {'SUPABASE_URL':'','SUPABASE_SERVICE_ROLE_KEY':'',
              'BAWASLU_STORAGE_PROJECT_REF':''}):
            self.assertEqual(public_read_storage_base(),
                             'https://bsekqkhgyjedcmptjnag.supabase.co')

    def test_read_never_uses_unknown_org_or_mismatched_config(self):
        url = ('postgresql+psycopg://postgres.otherproject1234567:pw@'
               'aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres')
        with patch('app.db.DATABASE_URL', url), patch.dict('os.environ',
             {'SUPABASE_URL':'','SUPABASE_SERVICE_ROLE_KEY':''}):
            self.assertIsNone(public_read_storage_base())
        known = ('postgresql+psycopg://postgres.bsekqkhgyjedcmptjnag:pw@'
                 'aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres')
        with patch('app.db.DATABASE_URL', known), patch.dict('os.environ',
             {'SUPABASE_URL':'https://zlssjosxrdgjxsxeewjm.supabase.co'}):
            self.assertIsNone(public_read_storage_base())

    def test_banner_listing_uses_public_read_while_upload_stays_locked(self):
        record=MagicMock(kind='project',entity_id=9,object_key='project/9/photo.webp',
                         updated_at=None)
        db=MagicMock()
        db.query.return_value.all.return_value=[record]
        with patch('app.banner_assets.profile',return_value={'id':'officer'}), patch(
            'app.banner_assets.has',return_value=True), patch(
            'app.banner_assets.public_read_storage_base',
            return_value='https://bsekqkhgyjedcmptjnag.supabase.co'), patch(
            'app.banner_assets.storage_config',return_value=None), patch(
            'app.banner_assets.target'):
            response=list_banners(user=MagicMock(),db=db)
        self.assertEqual(len(response['assets']),1)
        self.assertFalse(response['storage_configured'])
        self.assertIn('/storage/v1/object/public/bawaslu-ui-media/project/9/photo.webp',
                      response['assets'][0]['url'])

    def test_archived_candidate_is_not_authorized_for_image(self):
        person=MagicMock(type='Candidate',status='Archived')
        db=MagicMock()
        db.get.return_value=person
        with patch('app.banner_assets.has',return_value=True):
            with self.assertRaises(HTTPException) as error:
                target(db,{'id':'officer'},'candidate',2)
        self.assertEqual(error.exception.status_code,404)
