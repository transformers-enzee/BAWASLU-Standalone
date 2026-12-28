"""Small, server-controlled project/candidate imagery in a dedicated Supabase Storage bucket.

No browser storage credentials, no AI/crawler calls, and no image data in PostgreSQL.
The target Supabase project is explicitly configured; a GovIntel bucket is never inferred.
"""
from datetime import datetime
from io import BytesIO
from ipaddress import ip_address
from urllib.parse import quote, urlparse, urlsplit, urlunsplit, urljoin
from uuid import uuid4
import os
import socket
import re
import time
import warnings

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .access import allowed, audit, has, profile
from .auth import current_user
from .db import get_db
from .models import MonitoringCampaign, User, WatchlistItem, WorkspaceBannerAsset

router = APIRouter(prefix='/api/banner-assets', tags=['workspace-banners'])
BUCKET = 'bawaslu-ui-media'
MAX_INPUT = 4 * 1024 * 1024
MAX_OUTPUT = 2 * 1024 * 1024
VALID_INPUTS = {'image/jpeg', 'image/png', 'image/webp'}

# Only these two known BAWASLU projects may serve public workspace artwork.
# Public-read images require no service-role credentials; uploads still do.
BAWASLU_IMAGE_PROJECT_REFS = frozenset({
    'bsekqkhgyjedcmptjnag', 'zlssjosxrdgjxsxeewjm',
})


def public_read_storage_base():
    """Resolve only the connected BAWASLU database's public image origin.

    Keep public reads available on staging when privileged upload settings have
    not been configured. Never infer the bucket from a different Supabase org,
    an arbitrary URL, or browser-supplied data.
    """
    from sqlalchemy.engine.url import make_url
    from .db import DATABASE_URL
    try:
        database = make_url(DATABASE_URL)
        host = database.host or ''
        user = database.username or ''
        if host.startswith('db.') and host.endswith('.supabase.co'):
            ref = host[3:-len('.supabase.co')]
        elif host.endswith('.pooler.supabase.com') and user.startswith('postgres.'):
            ref = user[len('postgres.'):]
        else:
            return None
    except (TypeError, ValueError):
        return None
    if ref not in BAWASLU_IMAGE_PROJECT_REFS:
        return None
    specified = (os.getenv('SUPABASE_URL') or '').strip().rstrip('/')
    if specified and specified != 'https://' + ref + '.supabase.co':
        return None
    return 'https://' + ref + '.supabase.co'


def storage_config(required=True):
    base = (os.getenv('SUPABASE_URL') or '').strip().rstrip('/')
    key = (os.getenv('SUPABASE_SERVICE_ROLE_KEY') or '').strip()
    if not base or not key:
        if required:
            raise HTTPException(503, 'Banner storage unavailable: configure SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY on the BAWASLU backend.')
        return None
    u = urlparse(base)
    if u.scheme != 'https' or not u.hostname or not u.hostname.endswith('.supabase.co') or u.username or u.password or u.query or u.fragment or u.path:
        raise HTTPException(503, 'SUPABASE_URL must be the HTTPS API URL of the BAWASLU Supabase project.')
    project_ref = u.hostname.removesuffix('.supabase.co')
    if not project_ref or '.' in project_ref:
        raise HTTPException(503, 'SUPABASE_URL must be a project API hostname, not a database/pooler host.')
    expected_ref = (os.getenv('BAWASLU_STORAGE_PROJECT_REF') or '').strip()
    if not expected_ref:
        raise HTTPException(503, 'Set BAWASLU_STORAGE_PROJECT_REF to the dedicated BAWASLU Supabase project reference; GovIntel storage must not be reused.')
    if project_ref != expected_ref:
        raise HTTPException(503, 'Configured Storage project reference does not match the dedicated BAWASLU project. No upload attempted.')
    from sqlalchemy.engine.url import make_url
    from .db import DATABASE_URL
    database = make_url(DATABASE_URL)
    db_host = database.host or ''
    db_user = database.username or ''
    db_ref = (db_host[3:-len('.supabase.co')] if db_host.startswith('db.') and db_host.endswith('.supabase.co')
              else db_user.split('postgres.', 1)[1] if db_user.startswith('postgres.') else '')
    if db_ref and db_ref != project_ref:
        raise HTTPException(503, 'Storage project does not match the configured BAWASLU database. No upload attempted.')
    return base, key


def public_url(object_key, base=None):
    if base is None:
        base, _ = storage_config()
    return base + '/storage/v1/object/public/' + BUCKET + '/' + quote(object_key, safe='/')


def storage_headers(key):
    return {'apikey': key, 'Authorization': 'Bearer ' + key}


def target(db, actor, kind, entity_id, write=False):
    if kind not in ('candidate', 'project') or entity_id < 1:
        raise HTTPException(404, 'Banner target not found')
    if not has(actor, 'view_intelligence'):
        raise HTTPException(403, 'Access to monitoring imagery denied')
    if kind == 'candidate':
        row = db.get(WatchlistItem, entity_id)
        if not row or row.type != 'Candidate' or row.status == 'Archived' or not allowed(actor, row):
            raise HTTPException(404, 'Candidate not available')
        if write and not has(actor, 'manage_watchlist'):
            raise HTTPException(403, 'Manage Watchlist permission required')
    else:
        row = db.get(MonitoringCampaign, entity_id)
        if not row or not allowed(actor, row):
            raise HTTPException(404, 'Project not available')
        if write:
            from .campaigns import _editable
            from .access import can_manage_social_listening
            if not can_manage_social_listening(actor) or not _editable(actor, row):
                raise HTTPException(403, 'Only the project owner or national administrator can change its banner')
    return row


def optimize_image(raw, kind):
    if len(raw) > MAX_INPUT:
        raise HTTPException(413, 'Image must be 4 MB or less')
    try:
        Image.MAX_IMAGE_PIXELS = 20_000_000
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as original:
                if original.format not in ('JPEG', 'PNG', 'WEBP') or original.width * original.height > 20_000_000:
                    raise HTTPException(422, 'Upload a JPEG, PNG, or WebP image up to 20 megapixels')
                image = ImageOps.exif_transpose(original)
                if image.mode in ('RGBA', 'LA') or ('transparency' in image.info):
                    background = Image.new('RGB', image.size, '#f4f3f1')
                    background.paste(image.convert('RGBA'), mask=image.convert('RGBA').getchannel('A'))
                    image = background
                else:
                    image = image.convert('RGB')
                image.thumbnail((1100, 1400) if kind == 'candidate' else (1800, 1080), Image.Resampling.LANCZOS)
                output = BytesIO()
                image.save(output, 'WEBP', quality=79, method=5)
                payload = output.getvalue()
                if len(payload) > MAX_OUTPUT:
                    raise HTTPException(413, 'Image remains too large after compression; select a smaller image')
                return payload
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(422, 'Invalid or unsupported image; use JPEG, PNG, or WebP')



class RemoteImageRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


def _pinned_remote_url(raw_url):
    """Resolve public HTTPS host and pin the validated IPv4 for the actual TCP call.

    HTTPX is given the original hostname separately for Host, SNI and TLS cert
    verification. This prevents the DNS rebinding gap between check and connect.
    """
    if not isinstance(raw_url, str) or len(raw_url) > 2048 or raw_url.strip() != raw_url:
        raise HTTPException(422, 'Enter a direct public HTTPS image URL (maximum 2048 characters)')
    if any(ord(char) < 32 or ord(char) == 127 for char in raw_url):
        raise HTTPException(422, 'Image URL contains unsupported characters')
    try:
        parts = urlsplit(raw_url)
        host = parts.hostname
        port = parts.port
        if (parts.scheme != 'https' or not host or
                parts.username is not None or parts.password is not None or
                parts.fragment or port not in (None, 443)):
            raise HTTPException(422, 'Only direct public HTTPS image URLs are supported, without credentials or redirects')
        hostname = host.encode('idna').decode('ascii').lower()
    except (UnicodeError, ValueError):
        raise HTTPException(422, 'Enter a valid public HTTPS image URL')
    # IP literals, local hosts, malformed names and DNS shortcuts never qualify.
    if (len(hostname) > 253 or '.' not in hostname or
            hostname.endswith(('.local', '.localhost', '.internal', '.test', '.invalid')) or
            not re.fullmatch(r'[a-z0-9.-]+', hostname) or
            any(not label or len(label) > 63 or label[0] == '-' or label[-1] == '-'
                for label in hostname.split('.'))):
        raise HTTPException(422, 'Image URL must use a public domain name')
    try:
        ip_address(hostname)
    except ValueError:
        pass
    else:
        raise HTTPException(422, 'Image URL must use a public domain name, not an IP address')
    try:
        # IPv4 only: avoids NAT64/IPv4-mapped IPv6 and makes network pinning explicit.
        answers = socket.getaddrinfo(hostname, 443, socket.AF_INET, socket.SOCK_STREAM,
                                     socket.IPPROTO_TCP)
    except OSError:
        raise HTTPException(422, 'Could not resolve the public image hostname')
    addresses = sorted({answer[4][0] for answer in answers})
    if not addresses or any(not ip_address(addr).is_global for addr in addresses):
        raise HTTPException(422, 'Image URL resolves to a non-public network address')
    pinned = urlunsplit(('https', addresses[0], parts.path or '/', parts.query, ''))
    return pinned, hostname


def fetch_public_image(url):
    """Download one public image, revalidating/pinning every HTTPS redirect.

    No unvalidated hostname or private/internal IP is ever connected to, even if
    a public image host redirects to an internal address. Downloads never exceed
    4 MB and only approved raster MIME types are accepted.
    """
    started = time.monotonic()
    current_url = url
    # Wikimedia explicitly requires a descriptive User-Agent for programmatic
    # requests, including thumbnail downloads. Identify this manual-only client.
    user_agent = 'BAWASLU-Standalone-ImageImport/1.0 (https://bawaslu-standalone-hirz.onrender.com)'
    try:
        with httpx.Client(trust_env=False, follow_redirects=False,
                          timeout=httpx.Timeout(connect=4.0, read=5.0, write=5.0, pool=4.0)) as client:
            for hop in range(4):
                if time.monotonic() - started > 12:
                    raise HTTPException(504, 'Image download exceeded the 12-second limit')
                pinned_url, hostname = _pinned_remote_url(current_url)
                with client.stream('GET', pinned_url,
                                   headers={'Host': hostname, 'Accept': 'image/jpeg, image/png, image/webp',
                                            'Accept-Encoding': 'identity', 'User-Agent': user_agent},
                                   extensions={'sni_hostname': hostname}) as response:
                    if 300 <= response.status_code < 400:
                        location = response.headers.get('location', '').strip()
                        if not location:
                            raise HTTPException(422, 'Image server redirected without a destination; use a direct image URL')
                        if hop >= 3:
                            raise HTTPException(422, 'Image URL has too many redirects; use a direct image link')
                        # The next hop must pass _pinned_remote_url's own HTTPS,
                        # credential, DNS, and public-IP checks before connecting.
                        current_url = urljoin(current_url, location)
                        continue
                    if response.status_code != 200:
                        status = response.status_code
                        if status in (401, 403):
                            raise HTTPException(422, 'Image host denied automated download (HTTP ' + str(status) + '). Save the image and use Upload file, or try a different direct image URL.')
                        if status == 404:
                            raise HTTPException(422, 'Image not found (HTTP 404). Check the image URL or open its original Wikimedia Commons file page.')
                        if status == 429:
                            raise HTTPException(429, 'Image host rate-limited the download (HTTP 429). Try later or use Upload file.')
                        raise HTTPException(422, 'Image host returned HTTP ' + str(status) + '. Check the link or use Upload file.')
                    mime = response.headers.get('content-type', '').split(';', 1)[0].strip().lower()
                    if mime not in VALID_INPUTS:
                        raise HTTPException(415, 'The URL must return a JPEG, PNG, or WebP image')
                    size = response.headers.get('content-length', '').strip()
                    if size.isdecimal() and int(size) > MAX_INPUT:
                        raise HTTPException(413, 'Remote image is larger than the 4 MB import limit')
                    data = bytearray()
                    for chunk in response.iter_bytes(chunk_size=65536):
                        data.extend(chunk)
                        if len(data) > MAX_INPUT:
                            raise HTTPException(413, 'Remote image is larger than the 4 MB import limit')
                        if time.monotonic() - started > 12:
                            raise HTTPException(504, 'Image download exceeded the 12-second limit')
                    if not data:
                        raise HTTPException(422, 'The image URL returned an empty file')
                    return bytes(data)
    except httpx.TimeoutException:
        raise HTTPException(504, 'Image download timed out; use a smaller direct image or Upload file')
    except httpx.RequestError:
        raise HTTPException(502, 'Image host could not be reached securely; try again or use Upload file')


def _delete_remote(config, object_key):
    base, key = config
    with httpx.Client(timeout=15.0) as client:
        response = client.delete(base + '/storage/v1/object/' + BUCKET + '/' + quote(object_key, safe='/'),
                                 headers=storage_headers(key))
        return response.status_code in (200, 204, 404)


def _view(record, public_base=None):
    return {'kind': record.kind, 'entity_id': str(record.entity_id),
            'url': public_url(record.object_key, base=public_base),
            'updated_at': record.updated_at.isoformat() if record.updated_at else None}


def _save_banner_image(kind, entity_id, image, actor, db, config, source='file'):
    key_name = kind + '/' + str(entity_id) + '/' + uuid4().hex + '.webp'
    base, secret = config
    try:
        with httpx.Client(timeout=25.0) as client:
            result = client.post(base + '/storage/v1/object/' + BUCKET + '/' + quote(key_name, safe='/'),
                content=image, headers={**storage_headers(secret), 'Content-Type': 'image/webp',
                                        'Cache-Control': 'public, max-age=31536000, immutable',
                                        'x-upsert': 'false'})
        if result.status_code not in (200, 201):
            raise HTTPException(502, 'Image storage rejected the upload. Check that the BAWASLU bucket exists and permits image/webp files.')
    except httpx.HTTPError:
        raise HTTPException(502, 'Image storage is unreachable; no database changes were made')
    old_key = None
    try:
        row = db.query(WorkspaceBannerAsset).filter_by(kind=kind, entity_id=entity_id).one_or_none()
        if row is None:
            row = WorkspaceBannerAsset(kind=kind, entity_id=entity_id)
            db.add(row)
        else:
            old_key = row.object_key
        row.object_key = key_name
        row.updated_by = actor['id']
        row.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        try:
            _delete_remote(config, key_name)
        except httpx.HTTPError:
            pass
        raise HTTPException(500, 'Could not save the image reference; previous banner was preserved')
    # The active image is saved before any cleanup of the old unique object.
    if old_key and old_key != key_name:
        try:
            _delete_remote(config, old_key)
        except httpx.HTTPError:
            pass  # Failed cleanup cannot invalidate the new asset; retain audit.
    audit(db, actor, 'WorkspaceBannerAsset', f'{kind}:{entity_id}', 'BANNER_UPLOADED',
          {'format': 'WEBP', 'max_upload_mb': 4, 'storage_bytes': len(image), 'source': source})
    return {'asset': _view(row), 'saved': True}


@router.get('')
def list_banners(user: User = Depends(current_user), db: Session = Depends(get_db)):
    actor = profile(db, user)
    if not has(actor, 'view_intelligence'):
        raise HTTPException(403, 'Access to monitoring imagery denied')
    public_base = public_read_storage_base()
    if not public_base:
        return {'assets': [], 'storage_configured': False}
    try:
        # The storage write path continues to require three matching
        # environment settings and a backend-only service-role credential.
        can_write = bool(storage_config(required=False))
    except HTTPException:
        can_write = False
    assets = []
    for record in db.query(WorkspaceBannerAsset).all():
        try:
            target(db, actor, record.kind, record.entity_id)
        except HTTPException:
            continue
        assets.append(_view(record, public_base=public_base))
    return {'assets': assets, 'storage_configured': can_write,
            'public_read_available': True}


@router.post('/{kind}/{entity_id}')
async def upload_banner(kind: str, entity_id: int, file: UploadFile = File(...),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    actor = profile(db, user)
    target(db, actor, kind, entity_id, write=True)
    config = storage_config()
    if (file.content_type or '').lower() not in VALID_INPUTS:
        raise HTTPException(415, 'Upload a JPEG, PNG, or WebP image')
    raw = await file.read(MAX_INPUT + 1)
    if len(raw) > MAX_INPUT:
        raise HTTPException(413, 'Image must be 4 MB or less')
    image = optimize_image(raw, kind)
    return _save_banner_image(kind, entity_id, image, actor, db, config, source='file')


@router.post('/{kind}/{entity_id}/import-url')
def import_banner_url(kind: str, entity_id: int, payload: RemoteImageRequest,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    actor = profile(db, user)
    target(db, actor, kind, entity_id, write=True)
    config = storage_config()
    raw = fetch_public_image(payload.url)
    image = optimize_image(raw, kind)
    # A remote URL is never used as a saved image URL. Only a verified WebP
    # stored in the dedicated Supabase bucket will be served to the UI.
    return _save_banner_image(kind, entity_id, image, actor, db, config, source='url')





@router.delete('/{kind}/{entity_id}')
def remove_banner(kind: str, entity_id: int, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    actor = profile(db, user)
    target(db, actor, kind, entity_id, write=True)
    config = storage_config()
    row = db.query(WorkspaceBannerAsset).filter_by(kind=kind, entity_id=entity_id).one_or_none()
    if not row:
        return {'removed': False}
    key_name = row.object_key
    try:
        if not _delete_remote(config, key_name):
            raise HTTPException(502, 'Image could not be removed from storage; nothing changed')
    except httpx.HTTPError:
        raise HTTPException(502, 'Image storage is unreachable; nothing changed')
    db.delete(row)
    db.commit()
    audit(db, actor, 'WorkspaceBannerAsset', f'{kind}:{entity_id}', 'BANNER_REMOVED', {})
    return {'removed': True}
