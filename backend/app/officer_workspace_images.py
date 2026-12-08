"""Private small Officer V18 project covers and Watchlist portraits.

Images are display-only, never post evidence, candidate identity verification,
assessment input, or proof of account ownership. Stored in PostgreSQL/SQLite,
not Render's ephemeral public /uploads folder.
"""
from datetime import datetime, timezone
from io import BytesIO
from fastapi import APIRouter, Depends, HTTPException, File, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError
from PIL import Image, ImageOps, UnidentifiedImageError
from .db import get_db
from .auth import current_user
from .models import User, MonitoringCampaign, WatchlistItem, OfficerWorkspaceImage
from .access import profile, has, allowed, audit

router=APIRouter(prefix='/api/officer-workspace-images', tags=['Officer V18 Media'])
KINDS={'campaign':MonitoringCampaign,'candidate':WatchlistItem}
MAX_UPLOAD=4*1024*1024
MAX_SAVED=192*1024
MAX_PIXELS=12_000_000

def _access(db,p,kind,record_id,write=False):
    if kind not in KINDS or not str(record_id).isdigit() or int(record_id)<=0:
        raise HTTPException(404,'Display asset unavailable')
    if not has(p,'view_intelligence'):
        raise HTTPException(403,'Not permitted')
    row=db.get(KINDS[kind],int(record_id))
    if not row or not allowed(p,row) or (kind=='candidate' and row.type!='Candidate'):
        raise HTTPException(404,'Display asset unavailable')
    if write:
        if kind=='candidate' and not has(p,'manage_watchlist'):
            raise HTTPException(403,'Manage Watchlist permission required')
        if kind=='campaign' and not (
            has(p,'administration') and p.get('role')=='National Administrator'
            or has(p,'add_intelligence') and str(row.created_by)==str(p.get('id'))
        ):
            raise HTTPException(403,'Project editor permission required')
    return row

def _encode_photo(raw):
    if not raw or len(raw)>MAX_UPLOAD:
        raise ValueError('Choose an image of 4 MB or less')
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format not in ('JPEG','PNG','WEBP') or getattr(image,'n_frames',1)>1:
                raise ValueError('Only single-frame JPG, PNG or WEBP images are supported')
            if image.width*image.height>MAX_PIXELS or image.width<16 or image.height<16:
                raise ValueError('Image dimensions are outside the allowed range')
            image.verify()
        with Image.open(BytesIO(raw)) as image:
            resized=ImageOps.exif_transpose(image)
            resized.thumbnail((1100,840),Image.Resampling.LANCZOS)
            resized=resized.convert('RGB')
            for quality in (77,65,52):
                out=BytesIO()
                resized.save(out,format='WEBP',quality=quality,method=5)
                if out.tell()<=MAX_SAVED:
                    return out.getvalue()
            raise ValueError('Image remains too large; choose a smaller photo')
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as exc:
        raise ValueError('The file is not a valid supported image') from exc

@router.get('/{kind}')
def manifest(kind:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=profile(db,user)
    if kind not in KINDS:raise HTTPException(404,'Display assets unavailable')
    if not has(p,'view_intelligence'):raise HTTPException(403,'Not permitted')
    query=db.query(KINDS[kind])
    if kind=='candidate':query=query.filter(WatchlistItem.type=='Candidate')
    accessible={}
    for row in query.yield_per(200):
        if not allowed(p,row):continue
        writable=(kind=='candidate' and has(p,'manage_watchlist')) or (
            kind=='campaign' and (
                has(p,'administration') and p.get('role')=='National Administrator'
                or has(p,'add_intelligence') and str(row.created_by)==str(p.get('id'))))
        accessible[row.id]=writable
    try:
        imgs=db.query(OfficerWorkspaceImage.record_id,OfficerWorkspaceImage.revision).filter(
            OfficerWorkspaceImage.kind==kind,
            OfficerWorkspaceImage.record_id.in_(list(accessible))).all() if accessible else []
    except OperationalError:
        db.rollback()
        return {'available':False,'items':{},'editable_ids':[],
                'note':'Display image storage table has not been activated'}
    return {'available':True,
            'items':{str(k):v for k,v in imgs},
            'editable_ids':[str(k) for k,v in accessible.items() if v],
            'method':'AUTHORIZED_PRIVATE_WEBP_ONLY'}

@router.get('/{kind}/{record_id}')
def read_image(kind:str,record_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=profile(db,user)
    _access(db,p,kind,record_id)
    asset=db.get(OfficerWorkspaceImage,(kind,record_id))
    if not asset:raise HTTPException(404,'No saved display image')
    return Response(content=asset.image_data,media_type='image/webp',
        headers={'Cache-Control':'private, max-age=300','X-Content-Type-Options':'nosniff'})

@router.post('/{kind}/{record_id}')
async def save_image(kind:str,record_id:int,file:UploadFile=File(...),
                     user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=profile(db,user)
    _access(db,p,kind,record_id,write=True)
    try:
        raw=await file.read(MAX_UPLOAD+1)
        encoded=_encode_photo(raw)
    except ValueError as e:
        raise HTTPException(400,str(e))
    finally:
        await file.close()
    current=db.get(OfficerWorkspaceImage,(kind,record_id))
    if current:
        current.image_data=encoded
        current.revision+=1
        current.uploaded_at=datetime.now(timezone.utc).replace(tzinfo=None)
        current.uploaded_by=str(p['id'])
    else:
        current=OfficerWorkspaceImage(kind=kind,record_id=record_id,image_data=encoded,
                          media_type='image/webp',revision=1,uploaded_by=str(p['id']))
        db.add(current)
    db.commit()
    audit(db,p,'OfficerWorkspaceImage',kind+':'+str(record_id),'UPSERTED',
          {'revision':current.revision,'size_bytes':len(encoded),'display_only':True})
    return {'saved':True,'revision':current.revision,'size_bytes':len(encoded)}

@router.delete('/{kind}/{record_id}')
def delete_image(kind:str,record_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=profile(db,user)
    _access(db,p,kind,record_id,write=True)
    asset=db.get(OfficerWorkspaceImage,(kind,record_id))
    if asset:
        db.delete(asset);db.commit()
        audit(db,p,'OfficerWorkspaceImage',kind+':'+str(record_id),'REMOVED',{'display_only':True})
    return {'removed':True}
