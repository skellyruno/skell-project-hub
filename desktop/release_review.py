"""Unsigned release review export, not a release signer or deployment API."""
from __future__ import annotations
import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import time

CHECKS = ('build','native','security','host','artifact','licenses')
MAX_PACKAGE = 512 * 1024 * 1024
MAX_EVIDENCE = 4 * 1024 * 1024

class ReviewError(ValueError): pass

def require(ok, message):
    if not ok: raise ReviewError(message)

def github_json(path):
    # Caller constructs a fixed GitHub API path from validated identifiers.
    # No user URL, redirect, bearer, local credentials, or signing material.
    conn=http.client.HTTPSConnection('api.github.com',timeout=12)
    try:
        conn.request('GET',path,headers={'Accept':'application/vnd.github+json',
            'User-Agent':'Skell-Project-Hub-release-review'})
        res=conn.getresponse()
        require(res.status==200,'GitHub evidence unavailable (private repo, rate limit or missing run/artifact)')
        raw=res.read(2*1024*1024+1)
        require(len(raw)<=2*1024*1024,'GitHub response exceeds limit')
        return json.loads(raw)
    finally: conn.close()

def exact_hex(value,n):
    return isinstance(value,str) and re.fullmatch('[0-9a-f]{'+str(n)+'}',value) is not None and any(c!='0' for c in value)

def identifier(value):
    return isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',value) is not None

def positive(value):
    return type(value) is int and 0<value<2**53

def validate(meta):
    require(type(meta) is dict and set(meta)=={'repository','commit','run','artifact','product','version','key_id','object_id','free'},'Invalid review fields')
    require(type(meta['repository']) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}/[A-Za-z0-9_.-]{1,100}',meta['repository']) and all(p not in ('.','..') for p in meta['repository'].split('/')),'Invalid repository')
    require(exact_hex(meta['commit'],40) and exact_hex(meta['product'],32),'Full commit and product UUID required')
    require(positive(meta['run']) and positive(meta['artifact']),'Invalid run or artifact ID')
    require(positive(meta['key_id']) and meta['key_id']<2**32,'Invalid public release key ID')
    v=meta['version']
    require(isinstance(v,str) and re.fullmatch(r'(0|[1-9][0-9]{0,9})\.(0|[1-9][0-9]{0,9})\.(0|[1-9][0-9]{0,9})',v) and all(int(x)<2**32 for x in v.split('.')),'Stable version required')
    require(identifier(meta['object_id']) and type(meta['free']) is bool,'Invalid object identity or tier')

def hash_file(path,limit):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and 0<info.st_size<=limit,'Missing, unsafe or oversized review file: '+path.name)
    with path.open('rb') as f:
        before=os.fstat(f.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size==info.st_size and os.path.samestat(info,before),'Review file changed')
        h=hashlib.sha256();total=0
        while True:
            chunk=f.read(1024*1024)
            if not chunk: break
            total+=len(chunk)
            require(total<=limit,'Review file exceeds limit')
            h.update(chunk)
        after=os.fstat(f.fileno())
        require(total==before.st_size==after.st_size and before.st_mtime_ns==after.st_mtime_ns,'Review file changed while hashing')
    return h.hexdigest(),total

def prepare_review(meta,folder,fetch=github_json,now=None):
    validate(meta)
    now=int(time.time()) if now is None else now
    root=Path(folder)
    base='/repos/'+meta['repository']+'/actions/'
    run=fetch(base+'runs/'+str(meta['run']))
    require(type(run) is dict and run.get('id')==meta['run'] and run.get('head_sha')==meta['commit']
        and run.get('status')=='completed' and run.get('conclusion')=='success'
        and str((run.get('repository') or {}).get('full_name','')).lower()==meta['repository'].lower(),'Run does not prove successful build at exact commit')
    try:
        stamp=int(datetime.datetime.fromisoformat(run['updated_at'].replace('Z','+00:00')).timestamp())
    except (ValueError,KeyError,TypeError,AttributeError) as exc: raise ReviewError('Invalid run completion time') from exc
    require(0<=now-stamp<=86400,'Run evidence is older than 24 hours or future-dated')
    artifact=fetch(base+'artifacts/'+str(meta['artifact']))
    ref=artifact.get('workflow_run') or {}
    require(artifact.get('id')==meta['artifact'] and artifact.get('expired') is False and ref.get('id')==meta['run']
        and ref.get('head_sha')==meta['commit'],'Artifact does not belong to exact successful run')
    digest,size=hash_file(root/'package.zip',MAX_PACKAGE)
    require(artifact.get('digest')=='sha256:'+digest and artifact.get('size_in_bytes')==size,'Selected package does not match GitHub artifact bytes')
    checks={name:hash_file(root/(name+'.json'),MAX_EVIDENCE)[0] for name in CHECKS}
    require(len(set(checks.values()))==len(CHECKS),'Distinct evidence documents required')
    return {'schema':'skell-release-review-v1','status':'unsigned_review_only','repository':meta['repository'],
        'commit':meta['commit'],'run':meta['run'],'artifact':meta['artifact'],'observed_at':now,
        'run_completed_at':stamp,'free':meta['free'],'checks':checks,
        'manifest':{'key_id':meta['key_id'],'product':meta['product'],'digest':digest,'size':size,
                    'platform':1,'version':meta['version'],'object_id':meta['object_id']}}

def export_review(meta,folder,fetch=github_json):
    result=prepare_review(meta,folder,fetch)
    raw=(json.dumps(result,sort_keys=True,indent=2)+'\n').encode('utf-8')
    digest=hashlib.sha256(raw).hexdigest()
    path=Path(folder)/('skell-release-review-'+digest+'.json')
    # Exclusive create: never replace an earlier review or selected evidence.
    try:
        with path.open('xb') as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
    except FileExistsError:
        require(path.is_file() and not path.is_symlink() and path.stat().st_size==len(raw) and path.read_bytes()==raw,'Review output already exists with different content')
    return {'ok':True,'filename':path.name,'digest':digest,'status':result['status']}
