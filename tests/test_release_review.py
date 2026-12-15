import datetime
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from desktop.release_review import CHECKS,ReviewError,prepare_review,export_review

class ReleaseReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.package=b'QA only not a released VST3'
        (self.root/'package.zip').write_bytes(self.package)
        for name in CHECKS: (self.root/(name+'.json')).write_text(json.dumps({'fixture':name}),encoding='utf-8')
        self.meta={'repository':'skellyruno/test','commit':'a'*40,'run':123,'artifact':456,'product':'b'*32,'version':'1.2.3','key_id':7,'object_id':'private-fixture','free':False}
        self.now=1770000000
        self.run={'id':123,'head_sha':'a'*40,'status':'completed','conclusion':'success','repository':{'full_name':'skellyruno/test'},'updated_at':datetime.datetime.fromtimestamp(self.now,datetime.timezone.utc).isoformat()}
        self.artifact={'id':456,'workflow_run':{'id':123,'head_sha':'a'*40},'expired':False,'digest':'sha256:'+hashlib.sha256(self.package).hexdigest(),'size_in_bytes':len(self.package)}
    def fetch(self,path):
        self.assertIn(path,('/repos/skellyruno/test/actions/runs/123','/repos/skellyruno/test/actions/artifacts/456'))
        return self.run if '/runs/' in path else self.artifact
    def prepare(self): return prepare_review(self.meta,self.root,self.fetch,self.now)
    def test_exact_evidence_and_unsigned_packet(self):
        r=self.prepare()
        self.assertEqual(r['status'],'unsigned_review_only')
        self.assertEqual(r['manifest']['digest'],self.artifact['digest'][7:])
        self.assertEqual(tuple(r['checks']),CHECKS)
        self.assertNotIn('signature',json.dumps(r))
        self.assertNotIn(str(self.root),json.dumps(r))
    def test_reject_failed_stale_wrong_sha_or_wrong_artifact(self):
        for key,bad in [('conclusion','failure'),('head_sha','b'*40),('status','in_progress'),('updated_at','2000-01-01T00:00:00Z')]:
            old=self.run[key];self.run[key]=bad
            with self.assertRaises(ReviewError):self.prepare()
            self.run[key]=old
        self.artifact['workflow_run']['id']=789
        with self.assertRaises(ReviewError):self.prepare()
        self.artifact['workflow_run']['id']=123
        (self.root/'package.zip').write_bytes(b'changed')
        with self.assertRaises(ReviewError):self.prepare()
    def test_invalid_input_and_duplicate_evidence(self):
        self.meta['commit']='a'*10
        with self.assertRaises(ReviewError):self.prepare()
        self.meta['commit']='a'*40
        (self.root/'native.json').write_bytes((self.root/'build.json').read_bytes())
        with self.assertRaises(ReviewError):self.prepare()
    def test_export_no_private_content_or_overwrite(self):
        import time
        from unittest.mock import patch
        with patch('desktop.release_review.time.time',return_value=self.now):
            result=export_review(self.meta,self.root,self.fetch)
            self.assertEqual(export_review(self.meta,self.root,self.fetch),result)
        path=self.root/result['filename']
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),result['digest'])
        self.assertEqual(json.loads(path.read_text())['status'],'unsigned_review_only')
