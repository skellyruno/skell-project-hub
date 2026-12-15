import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature
from desktop.release_status import verify_status,canonical,DOMAIN,HEADER
from desktop.release_review import ReviewError

class StatusTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.key=Ed25519PrivateKey.generate()
        self.pub=self.key.public_key().public_bytes_raw().hex()
        m={'product':'b'*32,'digest':'c'*64,'key_id':7,'size':123,'platform':1,'version':'1.2.3','object_id':'fixture'}
        review={'schema':'skell-release-review-v1','status':'unsigned_review_only','manifest':m,'free':False}
        raw=json.dumps(review).encode();self.digest=hashlib.sha256(raw).hexdigest()
        (self.root/('skell-release-review-'+self.digest+'.json')).write_bytes(raw)
        manifest=HEADER.pack(b'SKREL1\x00\x00',7,bytes.fromhex(m['product']),bytes.fromhex(m['digest']),123,1,5,7)+b'1.2.3fixture'
        self.body={'schema':'skell-release-status-v1','product':m['product'],'version':m['version'],'decision':'a'*64,'manifest_sha256':hashlib.sha256(manifest).hexdigest(),'package_sha256':m['digest'],'free':False,'state':'withdrawn','reason':'security','issued_at':1000}
    def write(self,sign=True):
        path=self.root/'release-status.json'
        sig=self.key.sign(DOMAIN+canonical(self.body)).hex() if sign else 'f'*128
        path.write_text(json.dumps({'status':self.body,'signature':sig}),encoding='utf-8')
    def verify(self):return verify_status(self.root,self.digest,self.pub,1001)
    def test_receipt_identity_and_signature(self):
        self.write();self.assertEqual(self.verify()['state'],'withdrawn')
        self.write(False)
        with self.assertRaises(InvalidSignature):self.verify()
        self.body['manifest_sha256']='d'*64;self.write()
        with self.assertRaises(ReviewError):self.verify()
    def test_freshness_and_wrong_trust(self):
        self.write()
        with self.assertRaises(ReviewError):verify_status(self.root,self.digest,self.pub,1901)
        with self.assertRaises(InvalidSignature):verify_status(self.root,self.digest,Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex(),1001)
