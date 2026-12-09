"""Small, server-controlled project/candidate imagery in a dedicated Supabase Storage bucket.

No browser storage credentials, no AI/crawler calls, and no image data in PostgreSQL.
The target Supabase project is explicitly configured; a GovIntel bucket is never inferred.
"""
from datetime import datetime
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, urlparse
from uuid import uuid4
import os
import warnings

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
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


def public_url(object_key):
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
        if not row or row.type != 'Candidate' or not allowed(actor, row):
            raise HTTPException(404, 'Candidate not available')
        if write and not has(actor, 'manage_watchlist'):
            raise HTTPException(403, 'Manage Watchlist permission required')
    else:
        row = db.get(MonitoringCampaign, entity_id)
        if not row or not allowed(actor, row):
            raise HTTPException(404, 'Project not available')
        if write:
            from .campaigns import _editable
            if not _editable(actor, row):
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


def _delete_remote(config, object_key):
    base, key = config
    with httpx.Client(timeout=15.0) as client:
        response = client.delete(base + '/storage/v1/object/' + BUCKET + '/' + quote(object_key, safe='/'),
                                 headers=storage_headers(key))
        return response.status_code in (200, 204, 404)


def _view(record):
    return {'kind': record.kind, 'entity_id': str(record.entity_id),
            'url': public_url(record.object_key),
            'updated_at': record.updated_at.isoformat() if record.updated_at else None}


@router.get('')
def list_banners(user: User = Depends(current_user), db: Session = Depends(get_db)):
    actor = profile(db, user)
    if not has(actor, 'view_intelligence'):
        raise HTTPException(403, 'Access to monitoring imagery denied')
    config = storage_config(required=False)
    if not config:
        return {'assets': [], 'storage_configured': False}
    assets = []
    for record in db.query(WorkspaceBannerAsset).all():
        try:
            target(db, actor, record.kind, record.entity_id)
        except HTTPException:
            continue
        assets.append(_view(record))
    return {'assets': assets, 'storage_configured': True}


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
          {'format': 'WEBP', 'max_upload_mb': 4, 'storage_bytes': len(image)})
    return {'asset': _view(row), 'saved': True}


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
