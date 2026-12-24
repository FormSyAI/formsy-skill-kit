#!/usr/bin/env python3
"""FormSy host adapter. Standard library only, installed separately from any package."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time

NAME = 'formsy-skill-kit'
OLD = 'formsy-knowledge-absorption'
OPS = ('consult', 'apply', 'deliver')
FORMAT = 'FormSy/5.5'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), 'duplicate JSON key')
    return dict(pairs)


def read(path):
    require(path.is_file() and not path.is_symlink(), 'missing or linked '+path.name)
    return json.loads(path.read_text(encoding='utf8'), object_pairs_hook=unique)


def sha(raw):
    return 'sha256:'+hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode())


def discover():
    """Ask the current Codex installation for the selected working directory's inventory."""
    cwd=str(Path.cwd())
    proc=subprocess.Popen(['codex','app-server','--listen','stdio://'],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    try:
        def rpc(method, params, number=None):
            body=dict(method=method,params=params)
            if number is not None:
                body['id']=number
            proc.stdin.write(json.dumps(body).encode()+b'\n')
            if number is None:
                return
            end=time.monotonic()+12
            while time.monotonic()<end:
                if not select.select([proc.stdout],[],[],max(0,end-time.monotonic()))[0]:
                    break
                line=proc.stdout.readline()
                if not line:
                    raise RuntimeError('Codex disconnected')
                obj=json.loads(line)
                if obj.get('id')==number:
                    return obj['result']
            raise TimeoutError('skills/list timed out')
        rpc('initialize',dict(clientInfo=dict(name='formsy_knowledge_reader',title='FormSy',version='5.5.4'),
                              capabilities=dict(experimentalApi=True)),1)
        rpc('initialized',{})
        groups=rpc('skills/list',dict(cwds=[cwd],forceReload=True),2)['data']
        require(len(groups)==1 and str(Path(groups[0].get('cwd',cwd)).resolve())==cwd,'ambiguous worktree')
        return groups[0]['skills']
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def resolve(value):
    if not value.startswith('@'):
        return Path(value).expanduser().resolve(), None
    name,_,prefix=value[1:].partition('#')
    index=Path(os.getenv('FORMSY_KNOWLEDGE_HOME') or Path.home()/'.local/share/formsy/knowledge-packages').expanduser()
    opts=[]
    for item in index.glob('*.json'):
        if not item.stem.startswith(prefix):
            continue
        info=read(item)
        if info['name']==name:
            require(info['pin']=='sha256:'+item.stem,'bad index pin')
            opts.append((Path(info['path']).resolve(),info['pin']))
    require(len(opts)==1,'unknown or ambiguous name. Use an explicit path or @name#digest.')
    pkg, pin = opts[0]
    source = pkg/'source/SKILL.md'
    require(source.is_file() and not source.is_symlink(), 'missing skill source')
    raw = source.read_bytes()
    match = re.search(r'''(?m)^name:[ \t]*["']?([a-zA-Z0-9_.-]+)["']?[ \t]*$''',
                      raw.decode('utf8').replace('\r\n','\n'))
    require(name == (match[1] if match else 'skill-' + sha(raw)[7:19]), 'catalog name mismatch')
    return pkg, pin


def inspect_package(pkg,pins):
    require(pkg.is_dir() and (pkg/'checksums.json').is_file(),'unpublished or incomplete package')
    checks={}
    for p in pkg.rglob('*'):
        require(not p.is_symlink() and (p.is_file() or p.is_dir()),'unsafe package entry')
        if p.is_file() and p!=pkg/'checksums.json':
            checks[p.relative_to(pkg).as_posix()]=sha(p.read_bytes())
    require(checks==read(pkg/'checksums.json'),'package changed')
    pin=digest(checks)
    require(all(v is None or v==pin for v in pins),'package pin mismatch')
    require({'source/SKILL.md','knowledge.md','rules.json','support.json','cases.json','report.html',
             'manifest.json','audit.json','cards.json','engine/absorb.py','A.json','B.json','review.json'}<=set(checks),'missing files')
    manifest=read(pkg/'manifest.json')
    audit=read(pkg/'audit.json')
    require(manifest['engine'] in (('5.5.2','5.5.3','5.5.4') if 'reader_protocol' in manifest else ('5.5',)) and 'root' not in manifest,'unknown package format')
    require(audit['state']=='READY' and not audit['stats']['issues'],'not ready')
    rules=read(pkg/'rules.json')
    require(rules and digest(rules)==digest(audit['rules']) and len(rules)==audit['stats']['total_rules'],'rule mismatch')
    for rel,meta in manifest['files'].items():
        require(checks.get('source/'+rel)==meta['sha256'],'source mismatch')
    version=manifest.get('reader_protocol')
    require(('skill-kit.json' in checks)==(version is not None) and
            not (version and 'handoff.json' in checks),'ambiguous or missing descriptor')
    entry='skill-kit.json' if version else 'handoff.json'
    descriptor=read(pkg/entry) if entry in checks else {}
    if entry in checks:
        require(descriptor.get('format')==FORMAT and descriptor.get('guide')=='knowledge.md'
                and descriptor.get('rules')=='rules.json' and descriptor.get('rule_count')==len(rules),
                'invalid package descriptor')
    require((version is None and 'reader' not in descriptor) or
            (isinstance(version,str) and 'reader' in descriptor),'missing or inconsistent reader contract')
    reader=descriptor.get('reader')
    if version is not None:
        require(isinstance(reader,dict) and set(reader)=={'preferred','protocol','capabilities','fallback'},
                'unexpected reader fields')
        require(reader['preferred']==NAME and reader['fallback']=='knowledge.md'
                and reader['protocol']==version and re.fullmatch(r'\d+\.\d+',version),'unsafe reader')
        caps=reader['capabilities']
        require(isinstance(caps,list) and caps and len(set(caps))==len(caps) and set(caps)<=set(OPS),
                'invalid capability list')
    return pin,reader,rules


def select_reader(skills, reader, operation):
    home=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex').expanduser().resolve()
    for name in (NAME,OLD):
        candidates=[s for s in skills if s['name']==name]
        if not candidates:
            continue
        if len(candidates)!=1:
            return None,'AMBIGUOUS'
        s=candidates[0]
        if s.get('enabled') is not True:
            return None,'DISABLED'
        base=home/'skills'/name
        entry=base/'SKILL.md'
        if (s.get('scope')!='user' or Path(s['path']).resolve()!=entry or base.resolve()!=base
                or entry.is_symlink() or not entry.is_file()):
            return None,'UNTRUSTED'
        tool=base/'scripts/absorb.py'
        if not tool.is_file() or tool.resolve()!=tool:
            return None,'UNTRUSTED'
        if name==OLD:
            if reader is not None or not re.search(r'(?m)^  version: "5\.5\.1"$',entry.read_text()):
                return None,'OLD_STRICT_READER'
        else:
            spec=read(base/'reader.json')
            if spec['name']!=name or FORMAT not in spec['formats']:
                return None,'INCOMPATIBLE'
            if reader is None:
                if not spec.get('legacy'):
                    return None,'INCOMPATIBLE'
            elif reader['protocol'] not in spec['protocols'] or operation not in reader['capabilities']:
                return None,'INCOMPATIBLE'
            if operation not in spec['capabilities']:
                return None,'MISSING_CAPABILITY'
        return tool,name
    return None,'NOT_INSTALLED'


def verify_receipt(obj, rule_list, pin, paths, scopes, hashes):
    rows=obj['results']
    require(obj['scope']==scopes and len(rows)==len(paths)>0,'scope/file count mismatch')
    evidence=[]
    versions=set()
    ids=[r['rule_id']+'@'+r['version'] for r in rule_list]
    known={r['scope'] for r in rule_list}
    for row,path,h in zip(rows,paths,hashes):
        require(row['artifact']==str(path) and sha(path.read_bytes())==h,'input changed')
        ds=row['decisions']
        require([d['rule_ref'] for d in ds]==ids,'rule coverage mismatch')
        for r,d in zip(rule_list,ds):
            require(d['file_sha256']==h and d['role']==r['role'] and d['scope']==r['scope']
                    and d['verdict'] in {'P','U','F','N','NEEDS_CONTEXT'},'decision mismatch')
            versions.add(d['engine_ver'])
        hard=[d['verdict'] for d in ds if d['role'] in ('must','forbid')]
        pending=any(d['verdict'] in ('U','NEEDS_CONTEXT','F') and d['role'] not in
                    ('should','may','must','forbid') for d in ds)
        if 'F' in hard:
            status='FAIL'
        elif set(scopes)-known or pending or 'U' in hard or 'NEEDS_CONTEXT' in hard:
            status='REVIEW'
        elif 'P' in hard:
            status='PASS'
        elif all(d['verdict']=='N' for d in ds):
            status='NOT_APPLICABLE'
        else:
            status='REVIEW'
        require(status==row['status'],'file status mismatch')
        evidence.append([str(path),h,status])
    statuses={e[2] for e in evidence}
    gate=1 if 'FAIL' in statuses else 0 if statuses=={'PASS'} else 3
    require(len(versions)==1 and type(obj.get('gate_code')) is int and obj['gate_code']==gate
            and obj.get('receipt')==digest([pin,next(iter(versions)),scopes,evidence]),'missing or invalid receipt')
    return gate


def call_reader(tool,args,pkg,pin,rules):
    argv=[sys.executable,'-B',str(tool),args.action,str(pkg)]
    paths=[p.resolve() for p in args.files]
    hashes=[sha(p.read_bytes()) for p in paths]
    if args.action=='apply':
        argv.extend(map(str,paths))
        argv.append('--report-only')
    for flag,values in [('--scope',args.scope),('--rule',args.rule)]:
        for value in values:
            argv.extend([flag,value])
    if args.detail:
        argv.append('--detail')
    if args.to:
        argv.extend(['--to',str(args.to.resolve())])
    if args.register:
        argv.append('--register')
    argv.extend(['--pin',pin])
    result=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=120)
    require(result.returncode==0,'reader failed: '+result.stderr[:260])
    out=json.loads(result.stdout,object_pairs_hook=unique)
    info=out if args.action=='deliver' else out['package']
    require(info['pin']==pin and info['state']=='PUBLISHED','reader returned another version')
    if args.action=='apply':
        verify_receipt(out,rules,pin,paths,args.scope,hashes)
        if args.compact:
            for item in out['results']:
                item['decisions']=[{k:d[k] for k in ('rule_ref','verdict','reason','fact_paths')}
                                   for d in item['decisions']]
    if args.action=='consult':
        require(out['selected']==len(out['rules'])>0,'no rule result')
    if args.action=='deliver':
        inspect_package(Path(info['path']),[pin])
    return out


def route(args):
    pkg,index_pin=resolve(args.package)
    pin,reader,rules=inspect_package(pkg,[args.pin,index_pin])
    log=dict(operation=args.action,pin=pin,contract='legacy' if reader is None else reader['protocol'])
    try:
        snapshot=os.getenv('FORMSY_HOST_INVENTORY')
        if snapshot:
            context=json.loads(base64.b64decode(snapshot,validate=True))
            age=time.time()-context['ts']
            require(context['cwd']==str(Path.cwd()) and age>=0, 'invalid host inventory')
            skills=context['skills']
            require(isinstance(skills,list),'inventory unavailable')
            if age>=300:
                # Never reuse an expired selection or override a disabled reader.
                if select_reader(skills,reader,args.action)[0] is not None:
                    skills=discover()
                log['discovery']='refresh'
            else:
                log['discovery']='host'
        else:
            skills=discover()
            log['discovery']='live'
    except Exception as e:
        tool,reason=None,'DISCOVERY_UNAVAILABLE'
        log['discovery_error']=type(e).__name__
    else:
        tool,reason=select_reader(skills,reader,args.action)
    if not tool:
        guide=pkg/'knowledge.md'
        return dict(log,mode='REFERENCE_ONLY',reason=reason,executed=False,
                    guide=str(guide),warning='只能参考资料，未执行检查，无正式回执。'),3
    try:
        out=call_reader(tool,args,pkg,pin,rules)
        return dict(log,mode='READER',reader=reason,executed=True,result=out),out.get('gate_code',0)
    except Exception as e:
        return dict(log,mode='UNCONFIRMED',reader=reason,reason=str(e)[:280],
                    warning='缺少可信执行证据。不要转为阅读后放行。'),3


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument('action',choices=OPS)
    p.add_argument('package')
    p.add_argument('files',nargs='*',type=Path)
    p.add_argument('--pin')
    p.add_argument('--scope',action='append',default=[])
    p.add_argument('--rule',action='append',default=[])
    p.add_argument('--detail',action='store_true')
    p.add_argument('--compact',action='store_true')
    p.add_argument('--report-only',action='store_true',help='dialog output only, never use as a CI process gate')
    p.add_argument('--to',type=Path)
    p.add_argument('--register',action='store_true')
    a=p.parse_intermixed_args()
    if (bool(a.files)!=(a.action=='apply') or (a.scope and a.action=='deliver')
            or ((a.rule or a.detail) and a.action!='consult')
            or ((a.to or a.register) and a.action!='deliver')):
        p.error('invalid action parameters')
    try:
        payload,rc=route(a)
    except Exception as e:
        payload,rc=dict(mode='BLOCKED',reason=str(e)[:280],executed=False),2
    print(json.dumps(payload,ensure_ascii=False,separators=(',',':')))
    return 0 if a.report_only else rc


if __name__=='__main__':
    sys.exit(main())
