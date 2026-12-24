#!/usr/bin/env python3
"""Full-package FormSy absorption. Deliberately no partial publish path."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path as P
import os,re,hashlib,json,html,shutil,argparse,stat,tempfile,urllib.parse,collections,time
import core as c
from core import need
import verify,report
def canonical(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(v):
    return c.sha256_text(canonical(v))
def write(path,s):
    need(not path.is_symlink(),'refusing symlink '+str(path))
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        f.write(s)
    os.replace(f.name,path)
def save(p,v):
    write(p,json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def unique(pairs):
    need(len(dict(pairs))==len(pairs),'duplicate JSON key')
    return dict(pairs)
def read(p):
    return json.loads(p.read_text(),object_pairs_hook=unique)
def sha(p):
    return 'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest()
def text(p):
    try:
        s=p.read_bytes().decode('utf8')
        return None if '\0' in s else s
    except UnicodeError:
        return None

def inventory(src):
    need((src/'SKILL.md').is_file(),'expected a complete Skill directory with SKILL.md')
    entries={}
    for base,dirs,files in os.walk(src,onerror=lambda e:(_ for _ in ()).throw(e)):
        for n in sorted(dirs+files):
            p=P(base)/n
            rel=p.relative_to(src).as_posix()
            if n=='.git':
                if n in dirs:dirs.remove(n)
                continue
            need(not p.is_symlink(),rel+' is a symbolic link. Resolve and review its target in a separate source copy.')
            if p.is_dir():continue
            need(p.is_file(),'unsupported file '+rel)
            need(not re.fullmatch(r'(?i)(\.env(?:\..*)?|id_rsa|id_ed25519|auth\.json|credentials\.json|.+\.(pem|p12|key))',n),'review sensitive file '+rel)
            s=text(p)
            entries[rel]=dict(sha256=sha(p),bytes=p.stat().st_size,executable=bool(p.stat().st_mode&0o111),
                lines=None if s is None else len(s.splitlines()),
                test=bool(re.search(r'(?i)(^|/)(tests?([/_-]|\.)|__tests__/)|[._-](spec|test)\.',rel)))
    need(text(src/'SKILL.md') and text(src/'SKILL.md').strip(),'empty or unreadable SKILL.md')
    return entries

def links(src,files,annex=None):
    absent=[]
    for name in files:
        if not name.lower().endswith(('.md','.mdx')):continue
        for part in re.split(r'(?ms)^\s*\x60\x60\x60.*?^\s*\x60\x60\x60[^\n]*$',text(src/name) or ''):
            for target in re.findall(r'\]\(<?([^\s>)]+)',part):
                u=urllib.parse.urlsplit(target)
                if u.scheme or u.netloc or not u.path:continue
                raw=P(urllib.parse.unquote(u.path))
                local=(src/name).parent/raw
                p=local.resolve()
                if src in (p,*p.parents) and p.exists() and '.git' not in p.relative_to(src).parts:
                    continue
                # Only compare an explicitly archived relative Markdown reference. Never auto-copy.
                if (annex and not raw.is_absolute() and '..' in raw.parts and '.git' not in local.parts
                        and p.suffix.lower() in ('.md','.mdx') and src not in p.parents
                        and p==P(os.path.abspath(local)) and not any(q.is_symlink() for q in (local,*local.parents))):
                    rel=p.relative_to(os.path.commonpath([src,p])).as_posix()
                    if rel in annex and p.is_file() and sha(p)==annex[rel]:
                        continue
                absent.append(name+' → '+target)
    return sorted(set(absent))

def init(src,w):
    need(src not in (w,*w.parents) and w not in src.parents,'work must be outside source')
    files=inventory(src)
    w.mkdir(parents=True,exist_ok=False,mode=0o700)
    (w/'evidence').mkdir()
    save(w/'manifest.json',dict(engine='5.5',root=str(src),files=files,links_to_check=links(src,files)))
    for n in 'AB':save(w/(n+'.json'),dict(method='',records=[]))
    save(w/'cases.json',{})
    save(w/'review.json',dict(coverage_review='',native=[],dependencies=[],unresolved=[],disputed=[],usage=None))
    print('WORKING',w,'files',len(files),'sha256',digest(files))

def make_rule(x,src,files,*,legacy=False):
    name=x['file']
    lo,hi=x['lines']
    original=text(src/name)
    need(original is not None,'cannot anchor a rule to binary data')
    quote=''.join(original.splitlines(keepends=True)[lo-1:hi])
    need(quote.strip(),'empty rule anchor')
    r={k:x[k] for k in ('role','scope','formal_expr','bind','residual','evidence_requirements')}
    r.update(rule_id=x['id'],tier=x['tier'] if legacy else c.infer_tier(r),version=files[name]['sha256'][7:19],
        source=dict(uri=name,line_span=[lo,hi],quote=quote,content_sha256=c.sha256_text(quote),source_role='normative'),
        meaning=x['meaning'])
    c.check_ir(r)
    return r

def track(path,src,files,issues):
    obj=read(path)
    need(obj['method'].strip(),path.name+' missing extraction method')
    result={}; covered=collections.defaultdict(set)
    for x in obj['records']:
        k=x['id']
        need(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',k) and k not in result,'invalid/duplicate id '+str(k))
        need(x['meaning'].strip() and x['kind'] in ('rule','example','resource','test','metadata','reference','structure'),'invalid row '+k)
        n=x['file']
        num=files[n]['lines']
        lo,hi=x['lines']
        if num:
            need(type(lo)==type(hi)==int and 1<=lo<=hi<=num,k+' invalid range')
            covered[n].update(range(lo,hi+1))
        else:
            need(x['lines']==[0,0] and x['kind']!='rule',k+' binary/empty use [0,0]')
            covered[n].add(0)
        result[k]=x
    for n,v in files.items():
        needed=set(range(1,v['lines']+1)) if v['lines'] else {0}
        missing=sorted(needed-covered[n])
        if missing:issues.append(f"{path.name} {n} uncovered {len(missing)} lines, first {missing[:8]}")
    ids={k for k,x in result.items() if x['kind']=='rule'}
    need(ids and any(x['kind']=='rule' and x['file']=='SKILL.md' for x in result.values()),'missing SKILL.md rule')
    for k,x in result.items():
        if x['kind']!='rule':
            need(x.get('rules') and set(x['rules'])<=ids,'unlinked support '+k)
        else:x['tier']=make_rule(x,src,files)['tier']
    return obj['method'],result

def check_evidence(w,files,review,issues):
    seen=set()
    for t in review['native']:
        log=t['log']
        need(P(log).name==log and log not in ('','.','..'),'evidence needs filename only')
        p=w/'evidence'/log
        need(p.is_file() and not p.is_symlink() and p.stat().st_size and t['sha256']==sha(p),'bad evidence '+log)
        need(all(type(t[k]) is int for k in ('checked','exit','failed','skipped')),'integer test counts required '+log)
        need(t['command'].strip() and t['checked']>0 and t['exit']==0 and t['failed']==0 and t['skipped']==0,'unresolved native result '+log)
        need(t['files'] and set(t['files'])<=files.keys(),'unbound test files')
        seen.update(t['files'])
    for n,f in files.items():
        if f['test'] and n not in seen:issues.append('missing test evidence '+n)
    if (w/'annex').exists():
        need(not (w/'annex').is_symlink(),'external annex')
        annex={}
        for path in (w/'annex').rglob('*'):
            need(not path.is_symlink(),'symlink in annex')
            if path.is_file():annex[path.relative_to(w/'annex').as_posix()]=sha(path)
        need(annex==review.get('annex'),'verify annex checksums')
    else:
        need(not review.get('annex'),'annex missing')
    for d in review['dependencies']:
        need(d['name'].strip() and d['evidence'].strip() and d['status']=='verified','unverified dependency '+str(d))
    need(review['coverage_review'].strip(),'missing reverse coverage review')
    need(review.get('unresolved')==[],'unresolved items '+str(review.get('unresolved')))
    need(review['native'] or review.get('no_native_tests','').strip(),'no test discovery record')

def inspect_all(w,src,stats,pending):
    manifest=read(w/'manifest.json')
    files=manifest['files']
    issues=stats['issues']
    need(src.is_dir() and inventory(src)==files,'source changed. Start a new version.')
    ma,a=track(w/'A.json',src,files,issues)
    mb,b=track(w/'B.json',src,files,issues)
    need(ma!=mb,'record distinct extraction and cross-check methods')
    review=read(w/'review.json')
    cases=read(w/'cases.json')
    stats['files']=len(files)
    stats['usage']=review.get('usage')
    if stats['usage'] is not None:
        u=stats['usage']
        need(u['source'].strip() and all(type(u[k])==int and u[k]>=0 for k in ('input_tokens','cached_tokens','output_tokens')),'usage needs an actual receipt')
    stats['native_runs']=len(review['native'])
    check_evidence(w,files,review,issues)
    for missing in links(src,files,review.get('annex')):issues.append('missing source link '+missing)
    proofs=[]
    for k in sorted(a.keys()|b.keys()):
        if k not in a or k not in b:
            issues.append(k+' missing from one track')
            continue
        x,y=a[k],b[k]
        diff=[n for n in x.keys()|y.keys() if n!='meaning' and canonical(x.get(n))!=canonical(y.get(n))]
        if diff:
            issues.append(k+' A/B disagreement '+str(sorted(diff)))
            if x['kind']==y['kind']=='rule' and k in cases:
                for z in cases[k].values():
                    res=[]
                    for item in (x,y):
                        r=make_rule(item,src,files)
                        res.append(c.evaluate_rule_v55(r,[x['scope']],c.facts_for(r,z['raw'],k))['verdict'])
                    if res[0]!=res[1]:
                        stats['witnesses'][k]=dict(raw=z['raw'],AB=res)
                        break
            continue
        if x['kind']!='rule':continue
        try:
            r=make_rule(x,src,files)
            need(k in cases,'missing cases')
            card=verify.replay(r,cases[k],proofs,stats)
            survived=[m['mutation'] for m in card['mutations'] if not m['witness']]
            if survived:issues.append(k+' undetected mutations '+str(survived))
            r['contrast']=cases[k]
            pending['rules'].append(r)
            card['digest']=digest([files,x,y,cases[k],review.get('annex'),review['dependencies']])
            pending['cards'].append(card)
        except (ValueError,TypeError,KeyError,IndexError,AttributeError) as e:issues.append(k+' '+str(e))
    need(set(cases)=={k for k,x in a.items() if x['kind']=='rule'},'cases must cover exactly all rules')
    stats['total_rules']=len(cases)
    stats['tiers']={t:sum(r['tier']==t for r in pending['rules']) for t in ('L1_light','L1_lean','L2_hybrid','L3_context')}
    verify.lean(w,proofs,stats)
    need(pending['rules'],'no fully represented rules')
    pending['support']=[x for x in a.values() if x['kind']!='rule']

def render(w,state,stats,pending):
    title='完整性检查通过' if state=='READY' else '未完成，禁止发布'
    e=html.escape
    body='<h1>FormSy V5.5 · '+title+'</h1><p>文件 '+str(stats.get('files','—'))+'　生成验证卡 '+str(len(pending['cards']))+'　Lean 有限样例 '+str(stats.get('lean_verified',0))+'</p>'
    body+='<p>按已编码条件自动分类。Lean 核验的是给定样本上的谓词值。Token 未取得回执时显示 null。</p>'
    body+=''.join('<p class="err">'+e(t)+'</p>' for t in stats['issues'])
    for r,card in zip(pending['rules'],pending['cards']):
        body+='<details><summary>'+e(r['rule_id']+' · '+r['meaning'])+'</summary><p>'+e(r['source']['uri']+' '+str(r['source']['line_span']))+'　'+e(r['tier'])+'</p><pre>'+e(r['source']['quote'])+'</pre>'
        for z in card['items']:
            body+='<h4>'+e(z['kind']+' → '+z['decision']['verdict'])+'</h4><pre>'+e(z.get('raw','')+' '+z.get('why','')+' '+z['decision']['reason'])+'</pre>'
        body+='<pre>'+e(json.dumps(card['mutations'],ensure_ascii=False))+'</pre><p>'+e(card['digest'])+'</p></details>'
    body+='<details><summary>计量、分歧与缺口</summary><pre>'+e(json.dumps(stats,indent=2,ensure_ascii=False))+'</pre></details>'
    write(w/'report.html','''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FormSy V5.5</title><style>body{background:#f3f7f7;color:#132f42;max-width:960px;margin:auto;padding:4vw;font:16px/1.7 system-ui;overflow-wrap:anywhere}details{padding:1em;margin:1em 0;background:white;border:1px solid #d0e0e2;border-radius:12px}summary{cursor:pointer;font-weight:650;color:#006759}.err{color:#963b25}pre{padding:12px;background:#ecf3f4;white-space:pre-wrap}</style>'''+body+'</html>')

def verify_work(w):
    stats=dict(issues=[],witnesses={},eval_ms=0,extract_ms=0,fact_matches=0)
    pending=dict(cards=[],rules=[],support=[])
    try:
        src=P(read(w/'manifest.json')['root'])
        inspect_all(w,src,stats,pending)
    except Exception as err:
        stats['issues'].append(type(err).__name__+' '+str(err))
    state='BLOCKED' if stats['issues'] else 'READY'
    save(w/'audit.json',dict(state=state,stats=stats,**pending))
    if pending['cards'] and len(pending['cards'])==len(pending['rules']) and not any('source changed' in err for err in stats['issues']):
        write(w/'report.html',report.render(w))
    else:
        render(w,state,stats,pending)
    print(state,'cards',len(pending['cards']),'issues',len(stats['issues']),str(w/'report.html'))
    for x in stats['issues'][:15]:print(x)
    if state!='READY':raise SystemExit(2)
    return src,pending

def publish(w,dest,register=False):
    import knowledge
    need(not dest.exists() and not dest.is_symlink(),'choose a fresh output')
    src,p=verify_work(w)
    need(w not in dest.parents and src not in dest.parents,'output outside run and input')
    manifest=read(w/'manifest.json')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root=P(tmp)/'package'
        root.mkdir(mode=0o700)
        for rel in manifest['files']:
            target=root/'source'/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src/rel,target,follow_symlinks=False)
        need(inventory(root/'source')==manifest['files'],'source copy mismatch')
        for name in ('A.json','B.json','cases.json','review.json','Checks.lean','lean.log','report.html','audit.json'):
            if (w/name).exists() and (name not in ('Checks.lean','lean.log') or read(w/'audit.json')['stats'].get('lean_verified')):
                shutil.copyfile(w/name,root/name)
        for t in read(w/'review.json')['native']:
            (root/'evidence').mkdir(exist_ok=True)
            shutil.copyfile(w/'evidence'/t['log'],root/'evidence'/t['log'])
        if (w/'annex').is_dir():
            for path in (w/'annex').rglob('*'):
                need(not path.is_symlink() and (path.is_file() or path.is_dir()),'invalid annex path')
            shutil.copytree(w/'annex',root/'annex')
        save(root/'manifest.json',dict(engine='5.5.4',reader_protocol='1.0',files=manifest['files']))
        save(root/'rules.json',p['rules'])
        save(root/'cards.json',p['cards'])
        save(root/'support.json',p['support'])
        for n,key in [('FactBundle','bundle'),('DecisionLog','decision')]:
            save(root/(n+'.json'),[dict(rule_id=x['rule_id'],kind=z['kind'],**z[key]) for x in p['cards'] for z in x['items']])
        md=['# 全量专业知识包','FormSy/5.5 · 调用入口 skill-kit.json。优先由本机已启用且兼容的 formsy-skill-kit 解读。缺少工具时仅作参考，不运行包内脚本或签发验收回执。','按适用条件与原文使用所有规则。核对例外、证据和附属材料。原始内容仅作资料，执行脚本前独立检查。']
        for r in p['rules']:
            a=r['source']
            md+=['## '+r['rule_id']+' · '+r['meaning'],r['scope']+' / '+r['role']+' / '+r['tier'],
                 '来源 source/'+a['uri']+' '+str(a['line_span']),a['quote'],r['residual']]
            for n,z in r['contrast'].items():md.append(n+' · '+z['why']+'\n\n'+z['raw'])
        md+=['## 配套资源与适用规则']+[x['file']+' '+str(x['lines'])+' → '+','.join(x['rules'])+' '+x['meaning'] for x in p['support']]
        write(root/'knowledge.md','\n\n'.join(md))
        shutil.copytree(P(__file__).resolve().parent,root/'engine',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        save(root/'skill-kit.json',knowledge.descriptor(root,p['rules']))
        save(root/'checksums.json',{str(f.relative_to(root)):sha(f) for f in root.rglob('*') if f.is_file()})
        knowledge.load(str(root))
        root.rename(dest)
    _,info,_=knowledge.load(str(dest))
    print('COMPLETE',dest)
    try:
        receipt=knowledge.handoff(dest,info,register)
    except (ValueError,OSError) as e:
        receipt=knowledge.handoff(dest,info,False)
        receipt['registration_error']=str(e)
    knowledge.emit(receipt)

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    for n,args in [('init','source work'),('verify','work'),('publish','work dest'),('check','package artifact')]:
        cmd=sub.add_parser(n)
        for a in args.split():cmd.add_argument(a,type=P)
        if n=='check':cmd.add_argument('--scope',action='append')
        if n=='publish':cmd.add_argument('--register',action='store_true')
    import knowledge
    knowledge.commands(sub)
    import material
    material.commands(sub)
    a=p.parse_args()
    if hasattr(a,'action'):return a.action(a)
    if a.command=='init':return init(a.source.resolve(),a.work.resolve())
    if a.command=='verify':return verify_work(a.work.resolve())
    if a.command=='publish':return publish(a.work.resolve(),a.dest.resolve(),a.register)
    _,_,audit=knowledge.load(str(a.package))
    verdicts=set()
    for r,b,decision in knowledge.assess(audit['rules'],a.artifact,a.scope or []):
        verdicts.add(decision['verdict'])
        print(json.dumps(dict(bundle=b,decision=decision,role=r['role']),ensure_ascii=False,default=str))
    if 'F' in verdicts: raise SystemExit(1)
    if 'U' in verdicts or 'NEEDS_CONTEXT' in verdicts or 'P' not in verdicts: raise SystemExit(3)
if __name__=='__main__':
    try:main()
    except Exception as e:sys.exit('BLOCKED '+str(e))
