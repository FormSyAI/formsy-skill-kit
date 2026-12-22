"""Replay V5.5 cards against raw artifacts. No model calls or execution of source skills."""
import copy, json, os, subprocess, time, shutil
from pathlib import Path
import core as c
from core import need

def mutations(e):
    for i,x in enumerate(c.leaves(e)):
        op=x['op']
        edits=[]
        if op in ('cmp','compare_fields'):
            edits=[('cmp',{'gt':'ge','ge':'gt','lt':'le','le':'lt','eq':'ne','ne':'eq'}[x['cmp']])]
        if op in ('in_set','not_in_set'):
            edits=[('op','not_in_set' if op=='in_set' else 'in_set')]
        if op in ('floor_div_eq','ceil_div_eq') and x['unit']>1:
            edits=[('op','floor_div_eq' if op=='ceil_div_eq' else 'ceil_div_eq')]
        if op=='mul_eq':
            edits=[('mul',x['mul']+1)]
        for k,v in edits:
            m=copy.deepcopy(e)
            list(c.leaves(m))[i][k]=v
            yield str(i)+'.'+k+' → '+str(v),m
    if e['op'] in ('and','or'):
        yield 'and ↔ or',dict(e,op='or' if e['op']=='and' else 'and')
    yield '反转结论',dict(op='not',arg=e)

def replay(r,samples,proofs,stats):
    rows=[]
    rid=r['rule_id']
    ctx=[r['scope']]
    e=r['formal_expr']
    need(set(samples)=={'normal','boundary','counter'},'need normal/boundary/counter')
    vals=[]
    def run(label,raw,scope,ev,expected):
        t=time.perf_counter()
        b=c.facts_for(r,raw,label)
        stats['extract_ms']+=(time.perf_counter()-t)*1000
        t=time.perf_counter()
        log=c.evaluate_rule_v55(r,scope,b,ev)
        stats['eval_ms']+=(time.perf_counter()-t)*1000
        row=dict(kind=label,raw=raw,scope=scope,bundle=b,decision=log,expected=expected)
        rows.append(row)
        need(log['verdict']==expected,f"{label}: expected {expected}, got {log['verdict']}")
        return b
    for label in ('normal','boundary','counter'):
        z=samples[label]
        raw=z['raw']
        need(isinstance(raw,str) and raw.strip() and z['why'].strip(),label+' missing input or rationale')
        # External evidence is never simulated as present.
        b=run(label,raw,ctx,{},z['expect'])
        rows[-1]['why']=z['why']
        if e:
            actual={k:m['value'] for k,m in b['facts'].items() if m['status']=='observed'}
            gold=z['facts']
            need(set(gold)==set(r['bind']) and set(actual)==set(gold),'incomplete fact oracle')
            for k,v in gold.items():
                need(c.type_ok(v,r['bind'][k]['type']) and actual[k]==v and type(actual[k])==type(v),'fact mismatch '+k)
            stats['fact_matches']+=len(gold)
            truth=c.eval_expr(e,actual)
            need(type(z['holds']) is bool and z['holds']==truth,label+' incorrect predicate')
            if label!='boundary':
                need(truth==(label=='normal'),label+' must distinguish compliance')
            vals.append((label,actual,truth))
            proofs.append(c.theorem(e,actual,truth))
        else:
            need(z.get('review') in ('P','F') and (label=='boundary' or z['review']==('P' if label=='normal' else 'F')),'context cases need independent P/F labels')
            rows[-1]['review']=z['review']
    need(samples['normal']['raw']!=samples['counter']['raw'],'same positive and negative')
    missing=dict(artifact='missing',file_sha256=c.sha256_text(''),bundle_status='PARSE_ERROR',facts={},slices=[],extractor='absent')
    decision=c.evaluate_rule_v55(r,ctx,missing)
    need(decision['verdict']=='U','missing input not U')
    rows.append(dict(kind='missing',bundle=missing,decision=decision,expected='U'))
    if r['scope']=='always':
        run('global',samples['normal']['raw'],['another_scope'],{},samples['normal']['expect'])
    else:
        run('outside',samples['normal']['raw'],['other_'+r['scope']],{},'N')
    hits=[]
    if e:
        for name,m in mutations(e):
            witness=next((n for n,f,t in vals if c.eval_expr(m,f)!=t),None)
            hits.append(dict(mutation=name,witness=witness))
    return dict(rule_id=rid,items=rows,mutations=hits)

def lean(work,proofs,stats):
    if not proofs:
        return
    file=work/'Checks.lean'
    file.write_text('-- Finite reference examples and Python parity, not NL equivalence.\n'+''.join(proofs))
    tool=os.getenv('FORMSY_LEAN')
    if not tool:
        pinned=Path.home()/'.elan/toolchains/leanprover--lean4---v4.19.0/bin/lean'
        tool=str(pinned) if pinned.is_file() else shutil.which('lean')
    need(tool,'Lean 4 missing')
    t=time.perf_counter()
    p=subprocess.run([tool,str(file)],cwd=work,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    stats['lean_s']=time.perf_counter()-t
    stats['lean_cases']=len(proofs)
    (work/'lean.log').write_text(p.stdout)
    need(p.returncode==0,'Lean failed, see lean.log')
    stats['lean_verified']=len(proofs)
