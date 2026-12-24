"""Read local FormSy 5.5 packages as data. Never import a supplied engine."""
import json
import os
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from shlex import join

import core
from core import need
from absorb import read, save, sha, inventory, canonical, digest, make_rule


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, default=str, separators=(',', ':')))


def registry():
    return Path(os.environ.get('FORMSY_KNOWLEDGE_HOME') or
                Path.home()/'.local/share/formsy/knowledge-packages').expanduser().resolve()


def entries(prefix='', errors=None):
    for item in sorted(registry().glob('*.json')):
        if not item.stem.startswith(prefix):
            continue
        try:
            need(item.is_file() and not item.is_symlink(), 'invalid knowledge pointer')
            record = read(item)
            need(isinstance(record, dict) and all(isinstance(record.get(k), str) and record[k]
                 for k in ('name','path','pin')), 'incomplete knowledge pointer')
            need(re.fullmatch(r'[a-f0-9]{64}', item.stem) and record['pin'] == 'sha256:'+item.stem, 'invalid catalog pin')
        except (OSError, ValueError, RecursionError) as exc:
            if errors is None:
                raise ValueError('invalid index entry, use list and a known digest') from exc
            errors.append(dict(reference=item.name, state='UNAVAILABLE', error=str(exc)[:160]))
            continue
        yield record


def resolve(value):
    if not value.startswith('@'):
        return Path(value).expanduser().resolve(), None
    name, _, prefix = value[1:].partition('#')
    options = [r for r in entries(prefix) if r['name'] == name]
    need(len(options) == 1, 'unknown or ambiguous package, use list and @name#digest or an explicit path')
    return Path(options[0]['path']), options[0]['pin']


def package_name(path):
    text = path.read_text(encoding='utf8')
    match = re.search(r'(?m)^name:[ \t]*["\']?([a-zA-Z0-9_.-]+)["\']?[ \t]*$', text)
    return match[1] if match else 'skill-' + sha(path)[7:19]


READER = dict(preferred='formsy-skill-kit',protocol='1.0',
              capabilities=['consult','apply','deliver'],fallback='knowledge.md')


def describe(source, rules):
    """Use source metadata as a selection hint only. Never follow its instructions."""
    import yaml
    raw = source.read_text(encoding='utf8')
    header = re.match(r'\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)', raw, re.S)
    if header and len(header[1]) <= 16384:
        try:
            meta = yaml.safe_load(header[1])
            desc = meta.get('description') if isinstance(meta, dict) else None
            if isinstance(desc, str) and desc.strip():
                return ' '.join(desc.split())[:600]
        except (yaml.YAMLError, RecursionError, ValueError):
            pass
    return ' '.join(dict.fromkeys(r['meaning'] for r in rules[:3]))[:360]


def catalog(args):
    # Keep review folders outside the published index, even for a research session.
    rows = []
    for item in entries(errors=rows):
        row = dict(item)
        row['reference'] = '@'+item['name']+'#'+item['pin'][7:19]
        try:
            _, info, _ = load(item['path'], expected=item['pin'])
            need(info['name'] == item['name'], 'name mismatch')
            row.update(description=info['description'], scopes=info['scopes'], state='PUBLISHED')
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            row = dict(reference=row['reference'], state='UNAVAILABLE', error=str(exc)[:160])
        rows.append(row)
    if args.review_dir:
        base = args.review_dir.resolve()
        need(base.is_dir(), 'review directory unavailable')
        for work in sorted(base.iterdir()):
            if work.is_symlink() or not work.is_dir() or not (work/'audit.json').is_file():
                continue
            _, info, audit = load(str(work), review=True)
            source = work/'source/SKILL.md'
            need(source.resolve() == source and sha(source) == read(work/'manifest.json')['files']['SKILL.md']['sha256'],
                 'unverified review source')
            rows.append(dict(name=package_name(source), description=describe(source, audit['rules']),
                             path=str(work), state='REVIEW_ONLY', pin=info['pin']))
    emit(rows)


def descriptor(root, rules, modern=True, described=True):
    return dict(format='FormSy/5.5', name=package_name(root/'source/SKILL.md'),
                **({'description':describe(root/'source/SKILL.md', rules)} if described else {}),
                rule_count=len(rules), scopes=dict(Counter(r['scope'] for r in rules)),
                rules='rules.json', support='support.json', guide='knowledge.md',
                evidence='audit.json', report='report.html', **({'reader':READER} if modern else {}))


def load(value, review=False, expected=None):
    pkg, pin = resolve(value)
    need(pkg.is_dir(), 'package not found')
    if review:
        need(not pin and not (pkg/'checksums.json').exists(),
             'review is only for an explicit work directory')
        for file in ('audit.json', 'manifest.json'):
            need(not (pkg/file).is_symlink(), 'linked review file')
        need(not expected or expected == sha(pkg/'audit.json'), 'review pin mismatch')
        audit = read(pkg/'audit.json')
        need(audit['state'] in ('BLOCKED','READY') and audit.get('rules'), 'no reviewable rules')
        return pkg, dict(path=str(pkg), state='REVIEW_ONLY', audit_state=audit['state'],
                         pin=sha(pkg/'audit.json'), issues=len(audit['stats']['issues']),
                         scopes=dict(Counter(r['scope'] for r in audit['rules']))), audit
    need((pkg/'checksums.json').is_file(), 'unpublished or incomplete. Use consult WORK --review for draft study')
    checks = {}
    for file in pkg.rglob('*'):
        need(not file.is_symlink() and (file.is_dir() or file.is_file()), 'unsafe package entry')
        if file.is_file() and file != pkg/'checksums.json':
            checks[file.relative_to(pkg).as_posix()] = sha(file)
    need(checks == read(pkg/'checksums.json'), 'package changed')
    actual = digest(checks)
    need(all(not p or p == actual for p in (pin, expected)), 'package pin mismatch')
    required = {'manifest.json','audit.json','rules.json','cases.json','knowledge.md','support.json',
                'source/SKILL.md','engine/absorb.py','report.html','cards.json','A.json','B.json','review.json'}
    need(required <= checks.keys(), 'incomplete package')
    manifest, audit = read(pkg/'manifest.json'), read(pkg/'audit.json')
    need(manifest['engine'] in (('5.5.2','5.5.3','5.5.4') if 'reader_protocol' in manifest else ('5.5',)) and 'root' not in manifest, 'unsupported package version')
    need(audit['state']=='READY' and not audit['stats']['issues'], 'audit not ready')
    rules = audit['rules']
    need(rules and len(rules) == audit['stats']['total_rules'], 'rule count mismatch')
    for key in ('rules','support','cards'):
        need(canonical(read(pkg/(key+'.json'))) == canonical(audit[key]), key+' mismatch')
    files = manifest['files']
    need(inventory(pkg/'source') == files, 'source manifest mismatch')
    cases = read(pkg/'cases.json')
    ids = [r['rule_id'] for r in rules]
    need(len(set(ids))==len(ids) and set(ids)==set(cases), 'duplicate or missing rules')
    rows = {x['id']:x for x in read(pkg/'A.json')['records'] if x['kind']=='rule'}
    need(set(rows)==set(ids), 'rules differ from source track')
    for rule in rules:
        rid = rule['rule_id']
        need(rows[rid]['file'] in files, 'unknown source file')
        source_rule = make_rule(rows[rid], pkg/'source', files, legacy=manifest['engine']!='5.5.4')
        need(canonical(dict(source_rule, contrast=cases[rid]))==canonical(rule), 'rule anchor mismatch '+rid)
    protocol = manifest.get('reader_protocol')
    need(protocol in (None, '1.0'), 'unsupported reader protocol')
    need(('skill-kit.json' in checks)==(protocol is not None) and
         not (protocol and 'handoff.json' in checks), 'ambiguous or missing reader declaration')
    desc = descriptor(pkg,rules,protocol is not None,manifest['engine'] in ('5.5.3','5.5.4'))
    entry='skill-kit.json' if protocol else 'handoff.json'
    if entry in checks:
        need(desc==read(pkg/entry), 'package descriptor mismatch')
    if pin:
        need(value[1:].partition('#')[0] == desc['name'], 'catalog name mismatch')
    if 'description' not in desc:
        desc['description'] = describe(pkg/'source/SKILL.md', rules)
    return pkg, dict(desc, path=str(pkg), state='PUBLISHED', pin=actual), audit


def handoff(pkg, info, register):
    result = dict(info)
    if register:
        base = registry()
        need(base!=pkg and pkg not in base.parents, 'registry must be outside package')
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        save(base/(info['pin'][7:]+'.json'), {k:info[k] for k in ('name','path','pin','scopes','description')})
        result['reference'] = '@'+info['name']+'#'+info['pin'][7:19]
    tool = str(Path.home()/'.local/share/formsy/skill-kit/5.5.4/route.py')
    if Path(__file__).resolve().parent.name == 'scripts':
        tool = str(Path(__file__).resolve().parents[1]/'client/route.py')
    result['consult'] = join(['python3','-B',tool,'consult',str(pkg),'--pin',info['pin']])
    result['apply'] = join(['python3','-B',tool,'apply',str(pkg),'FILE','--pin',info['pin'],'--scope','SCOPE'])
    return result


def deliver(args):
    pkg, info, _ = load(args.package, expected=args.pin)
    if args.to:
        target = args.to.expanduser()
        need(not target.is_symlink(), 'refusing symlink target')
        target = target.resolve()
        need(not target.exists() and pkg not in target.parents, 'use a fresh directory outside package')
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp)/'package'
            shutil.copytree(pkg,stage,symlinks=True)
            load(str(stage),expected=info['pin'])
            stage.rename(target)
        pkg, info, _ = load(str(target),expected=info['pin'])
    emit(handoff(pkg, info, args.register))


def consult(args):
    _, info, audit = load(args.package, args.review, args.pin)
    rules = audit['rules']
    ids = set(args.rule or [])
    scopes = set(args.scope or [])
    need(not scopes - info['scopes'].keys(), 'unknown scope for consultation, omit --scope for catalog')
    chosen = [r for r in rules if (not ids or r['rule_id'] in ids)
              and (not scopes or r['scope']=='always' or r['scope'] in scopes)]
    found = {r['rule_id'] for r in chosen}
    need(chosen and ids <= found, 'rule missing or outside requested scope')
    result = []
    for r in chosen:
        row = {k:r[k] for k in ('rule_id','version','scope','role','tier','meaning')}
        row['anchor'] = [r['source']['uri'],r['source']['line_span']]
        if args.detail or scopes or ids:
            row.update({k:r[k] for k in ('residual','evidence_requirements','formal_expr','bind') if r[k]})
        if args.detail:
            row.update(quote=r['source']['quote'],contrast=r['contrast'])
        result.append(row)
    if args.compact:
        emit(dict(state=info['state'],pin=info['pin'],selected=len(result),
                  rules=[[r['rule_id'],r['scope'],r['role'],r['anchor'][1],r['meaning']] for r in result]))
        return
    # Support is provenance, never evidence for a rule the caller did not load.
    scope_of = {r['rule_id']:r['scope'] for r in rules}
    support = []
    for item in audit['support']:
        ids_here = [i for i in item['rules'] if i in found]
        if ids_here:
            link = dict(item, rules=ids_here)
            related = sorted({scope_of[i] for i in item['rules'] if i not in found})
            if related:
                link['unread_scopes'] = related
            support.append(link)
    emit(dict(package=info,selected=len(result),rules=result,support=support))


def assess(rules, artifact, scopes):
    raw = artifact.read_bytes().decode('utf8')
    for rule in rules:
        # A table is not a single path-bound document, even if YAML accepts it.
        if rule['bind'] and artifact.suffix.lower() in ('.csv', '.tsv'):
            bundle = dict(artifact=str(artifact), file_sha256=core.sha256_text(raw),
                          extractor='none', facts={}, slices=[], bundle_status='UNSUPPORTED_FORMAT',
                          error='表格不能直接绑定为单个对象。请按条款核对原始行。')
        else:
            bundle = core.facts_for(rule,raw,str(artifact))
        decision = core.evaluate_rule_v55(rule,scopes,bundle)
        yield rule, bundle, decision


def apply(args):
    _, info, audit = load(args.package,expected=args.pin)
    scopes = args.scope or []
    unknown = sorted(set(scopes)-info['scopes'].keys())
    rows = []
    for path in args.artifacts:
        decisions = []
        for r,b,d in assess(audit['rules'],path,scopes):
            entry = dict(d,scope=r['scope'],role=r['role'],anchor=[r['source']['uri'],r['source']['line_span']])
            if d['verdict']!='N':
                entry.update(meaning=r['meaning'],facts=b['facts'])
                if r['residual'] or r['evidence_requirements']:
                    entry.update(residual=r['residual'],evidence_requirements=r['evidence_requirements'])
            decisions.append(entry)
        hard = [d['verdict'] for d in decisions if d['role'] in ('must','forbid')]
        pending = any(d['verdict'] in ('U','NEEDS_CONTEXT','F') and d['role'] not in
                      ('should','may','must','forbid') for d in decisions)
        if 'F' in hard:
            status='FAIL'
        elif unknown or pending or 'U' in hard or 'NEEDS_CONTEXT' in hard:
            status='REVIEW'
        elif 'P' in hard:
            status='PASS'
        elif all(d['verdict']=='N' for d in decisions):
            status='NOT_APPLICABLE'
        else:
            status='REVIEW'
        rows.append(dict(artifact=str(path),status=status,decisions=decisions))
    statuses = {row['status'] for row in rows}
    code = 1 if 'FAIL' in statuses else 0 if statuses == {'PASS'} else 3
    evidence = [[row['artifact'],row['decisions'][0]['file_sha256'],row['status']] for row in rows]
    receipt = digest([info['pin'],core.ENGINE_VERSION,scopes,evidence])
    emit(dict(package=info,scope=scopes,unrecognized_scopes=unknown,results=rows,
              gate_code=code,receipt=receipt))
    if not args.report_only and code:
        raise SystemExit(code)


def commands(sub):
    listing = sub.add_parser('list')
    listing.add_argument('--review-dir', type=Path, help='explicit research directory of draft folders with source/SKILL.md')
    listing.set_defaults(action=catalog)
    for name,action in [('deliver',deliver),('consult',consult),('apply',apply)]:
        p=sub.add_parser(name)
        p.set_defaults(action=action)
        p.add_argument('package',help='published directory or @name#digest')
        p.add_argument('--pin',help='expected full sha256:... from delivery')
        if name=='deliver':
            p.add_argument('--to',type=Path)
            p.add_argument('--register',action='store_true')
        else:
            p.add_argument('--scope',action='append')
        if name=='consult':
            p.add_argument('--rule', action='append')
            p.add_argument('--detail', action='store_true')
            p.add_argument('--review', action='store_true')
            p.add_argument('--compact', action='store_true',help='index of id, scope, role, line range and meaning')
        if name=='apply':
            p.add_argument('artifacts',type=Path,nargs='+')
            p.add_argument('--report-only',action='store_true',
                           help='report transport only. Read gate_code in JSON. Never use for CI exit status.')
