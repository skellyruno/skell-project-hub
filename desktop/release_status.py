"""Offline import of separately signed release status, not a release control API.

Public trust is provisioned outside the WebView by the operator environment.
A copied JSON receipt is never a grant, a download URL, or an offline license.
"""
import hashlib
import json
import os
import re
import struct
import time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
try:
    from .release_review import exact_hex,require
except ImportError:
    from release_review import exact_hex,require

DOMAIN=b'SKELL-RELEASE-STATUS-V1\x00'
HEADER=struct.Struct('>8sI16s32sQBBB')
REASONS=('integrity','security','stability','compatibility','rights','other')
def canonical(d):
    return json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')

def read_json(path):
    require(path.is_file() and not path.is_symlink(),'Missing or unsafe receipt')
    with path.open('rb') as f: raw=f.read(16385)
    require(0<len(raw)<=16384,'Receipt exceeds limit')
    def unique(pairs):
        d={}
        for k,v in pairs:
            require(k not in d,'Duplicate JSON key');d[k]=v
        return d
    return raw,json.loads(raw.decode('utf-8'),object_pairs_hook=unique)

def verify_status(folder,review_digest,key,now=None):
    require(exact_hex(review_digest,64) and exact_hex(key,64),'Provisioned public status key and review digest required')
    root=Path(folder)
    raw,review=read_json(root/('skell-release-review-'+review_digest+'.json'))
    require(hashlib.sha256(raw).hexdigest()==review_digest and review.get('schema')=='skell-release-review-v1' and review.get('status')=='unsigned_review_only','Review digest mismatch')
    m=review['manifest']
    v=m['version'].encode('ascii');o=m['object_id'].encode('ascii')
    require(1<=len(v)<=64 and 1<=len(o)<=128 and exact_hex(m['product'],32) and exact_hex(m['digest'],64),'Invalid review manifest')
    manifest=HEADER.pack(b'SKREL1\x00\x00',m['key_id'],bytes.fromhex(m['product']),bytes.fromhex(m['digest']),m['size'],m['platform'],len(v),len(o))+v+o
    _,packet=read_json(root/'release-status.json')
    require(type(packet) is dict and set(packet)=={'status','signature'},'Invalid status envelope')
    body=packet['status']
    require(type(body) is dict and set(body)=={'schema','product','version','decision','manifest_sha256','package_sha256','free','state','reason','issued_at'},'Invalid status fields')
    require(exact_hex(packet['signature'],128),'Invalid status signature')
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(packet['signature']),DOMAIN+canonical(body))
    require(body['schema']=='skell-release-status-v1' and body['product']==m['product'] and body['version']==m['version'] and body['package_sha256']==m['digest'] and body['manifest_sha256']==hashlib.sha256(manifest).hexdigest() and type(body['free']) is bool and body['free'] is review['free'] and exact_hex(body['decision'],64),'Status does not match reviewed artifact')
    require(body['state'] in ('published','disabled','withdrawn') and (body['reason'] in REASONS if body['state']=='withdrawn' else body['reason']==''),'Invalid release state')
    now=int(time.time()) if now is None else now
    require(type(body['issued_at']) is int and 0<=now-body['issued_at']<=900,'Status snapshot expired or future-dated')
    return {'ok':True,'review_digest':review_digest,'state':body['state'],'reason':body['reason'],'issued_at':body['issued_at'],'decision':body['decision'],'manifest_sha256':body['manifest_sha256']}

def configured_key():
    # Public key only. Do not read a key from a selected receipt or JS input.
    return os.environ.get('SKELL_RELEASE_STATUS_PUBLIC_KEY','')
