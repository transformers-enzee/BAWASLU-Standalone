import io
import unittest
from PIL import Image
from fastapi import HTTPException
from unittest.mock import Mock,patch
from types import SimpleNamespace
from app.officer_workspace_images import _encode_photo,_access,MAX_SAVED
from app.models import MonitoringCampaign,WatchlistItem

class PhotoSafetyTests(unittest.TestCase):
    def photo(self,fmt='PNG',size=(350,250)):
        f=io.BytesIO()
        Image.new('RGB',size,(80,120,145)).save(f,format=fmt)
        return f.getvalue()
    def test_verified_and_transcoded(self):
        for fmt in ('PNG','JPEG','WEBP'):
            with self.subTest(fmt=fmt):
                data=_encode_photo(self.photo(fmt))
                self.assertLessEqual(len(data),MAX_SAVED)
                with Image.open(io.BytesIO(data)) as img:
                    self.assertEqual(img.format,'WEBP')
                    self.assertEqual(img.size,(350,250))
    def test_reject_invalid_and_oversized(self):
        for data in (b'',b'not image bytes',b'a'*(4*1024*1024+1)):
            with self.assertRaises(ValueError):_encode_photo(data)
    def test_animated_not_supported(self):
        a,b=Image.new('RGB',(50,50)),Image.new('RGB',(50,50),(200,0,0))
        f=io.BytesIO();a.save(f,format='WEBP',save_all=True,append_images=[b],duration=100,loop=0)
        with self.assertRaises(ValueError):_encode_photo(f.getvalue())
    def test_private_read_permission(self):
        db=Mock()
        record=SimpleNamespace(id=1,created_by='7',status='DRAFT')
        db.get.return_value=record
        p={'id':'7','status':'Active','role':'National Analyst','permissions':{'view_intelligence':False}}
        with self.assertRaises(HTTPException) as ctx:_access(db,p,'campaign',1)
        self.assertEqual(ctx.exception.status_code,403)
    def test_own_project_edit_only(self):
        db=Mock()
        record=SimpleNamespace(id=1,created_by='9',status='DRAFT')
        db.get.return_value=record
        p={'id':'7','status':'Active','role':'National Analyst','geographic_scope':'Nationwide',
            'permissions':{'view_intelligence':True,'add_intelligence':True}}
        with self.assertRaises(HTTPException) as ctx:_access(db,p,'campaign',1,write=True)
        self.assertEqual(ctx.exception.status_code,403)
    def test_cross_scope_denied(self):
        db=Mock()
        record=SimpleNamespace(id=1,created_by='7',status='DRAFT',province='Jawa Barat')
        db.get.return_value=record
        p={'id':'7','status':'Active','role':'Provincial Analyst','province':'Jawa Timur','geographic_scope':'Province',
            'permissions':{'view_intelligence':True,'add_intelligence':True}}
        with patch('app.officer_workspace_images.allowed',return_value=False):
            with self.assertRaises(HTTPException) as ctx:_access(db,p,'campaign',1)
        self.assertEqual(ctx.exception.status_code,404)
