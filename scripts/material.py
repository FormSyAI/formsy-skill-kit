"""Use an audited source file from one pinned package. No package-side entrypoints."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

from absorb import read
from core import need
from knowledge import load, emit

KIT = Path(__file__).resolve().parents[1]
# Host-managed file, deliberately outside the knowledge package.
POLICY = KIT / 'programs.json'
PROFILE = '''(version 1)
(deny default)
(allow process-exec (literal (param "PY")))
(allow file-read* file-map-executable (literal "/") (subpath "/usr") (subpath "/System")
    (subpath "/Library/Developer/CommandLineTools"))
(allow file-read* (subpath (param "STAGE")) (literal "/dev/null")
    (literal "/dev/urandom") (literal "/dev/random"))
(allow sysctl-read file-read-metadata)'''


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def isolated(code, data, flag):
    """Only vetted, single-input, stdout-only Python. No unsandboxed fallback."""
    fw = Path('/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework')
    py = (fw/'Versions/Current/Resources/Python.app/Contents/MacOS/Python').resolve()
    guard = Path('/usr/bin/sandbox-exec')
    need(guard.is_file() and py.is_file() and fw in py.parents, 'isolated runtime unavailable')
    with tempfile.TemporaryDirectory(dir='/private/tmp') as tmp, tempfile.TemporaryFile() as output:
        (Path(tmp)/'main.py').write_bytes(code)
        (Path(tmp)/'data').write_bytes(data)
        wrapper = ("import resource,runpy;resource.setrlimit(resource.RLIMIT_FSIZE,(131072,131072));"
                   "runpy.run_path('main.py',run_name='__main__')")
        cmd = [guard, '-D', 'PY='+str(py), '-D', 'STAGE='+tmp, '-p', PROFILE,
               py, '-I', '-B', '-S', '-c', wrapper, flag, 'data']
        proc = subprocess.run(cmd, cwd=tmp, stdin=subprocess.DEVNULL, stdout=output,
                              stderr=subprocess.STDOUT, timeout=6, env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        output.seek(0)
        raw = output.read(131072)
        need(len(raw)<131072, 'output too large')
        return dict(exit=proc.returncode, output=raw.decode('utf-8'), output_sha256=digest(raw))


def material(args):
    need(re.fullmatch('sha256:[0-9a-f]{64}', args.pin), 'full pin required')
    pkg, info, audit = load(args.package, expected=args.pin)
    assets = read(pkg/'manifest.json')['files']
    annex = {n[6:]:d for n,d in read(pkg/'checksums.json').items() if n.startswith('annex/')}
    need(annex == (read(pkg/'review.json').get('annex') or {}), 'annex mismatch')
    need(not args.annex or args.copy is not None, '--annex is copy-only')
    log = dict(pin=info['pin'], package=info['name'])
    targets = [args.copy, args.run]
    if not any(x is not None for x in targets):
        need(args.to is None and args.input is None, 'choose --copy or --run')
        return emit(dict(log, annex=[dict(file=n, sha256=v, bytes=(pkg/'annex'/n).stat().st_size)
            for n,v in annex.items()], files=[dict(file=n, sha256=v['sha256'], bytes=v['bytes'],
            rules=sorted({r['rule_id'] for r in audit['rules'] if r['source']['uri']==n} |
                         {i for x in audit['support'] if x['file']==n for i in x['rules']}))
            for n,v in assets.items() if n!='SKILL.md']))
    name = args.copy if args.copy is not None else args.run
    if args.annex:
        need(name in annex, 'use an exact annex path')
        root, expected = pkg/'annex', annex[name]
        log['annex'] = True
    else:
        need(name in assets and name!='SKILL.md', 'use an exact source material path')
        root, expected = pkg/'source', assets[name]['sha256']
    path = root/name
    need(root in path.parents and path.resolve()==path and path.is_file(), 'invalid material path')
    raw = path.read_bytes()
    need(digest(raw)==expected, 'material changed')
    log.update(file=name, sha256=digest(raw))
    if args.copy is not None:
        need(args.to and not args.input, 'copy requires --to only')
        out = Path(args.to).absolute()
        need(out.resolve()==out and pkg not in out.parents and KIT not in out.parents,
             'use a fresh file outside package and kit')
        with open(out, 'xb', opener=lambda p,flags: os.open(p,flags,0o600)) as dst:
            dst.write(raw)
        return emit(dict(log, action='copy', path=str(out)))
    need(args.input and not args.to and name.endswith('.py'), 'run requires Python and --input only')
    need(POLICY.is_file() and not POLICY.is_symlink() and pkg not in POLICY.parents, 'no host program binding')
    flag = read(POLICY).get(info['pin'],{}).get(name)
    need(isinstance(flag,str) and re.fullmatch('--[a-z][a-z0-9-]*',flag), 'unbound program')
    src = Path(args.input).absolute()
    need(src.resolve()==src and src.is_file() and src.stat().st_size<=8388608 and
         pkg not in src.parents and KIT not in src.parents, 'expected a small local project input')
    data = src.read_bytes()
    result = isolated(raw,data,flag)
    emit(dict(log, action='run', input_sha256=digest(data), flag=flag, **result))
    if result['exit']:
        raise SystemExit(3)


def commands(sub):
    p = sub.add_parser('material', help='list, copy or run a pinned source material')
    p.add_argument('package')
    p.add_argument('--pin', required=True)
    p.add_argument('--annex', action='store_true', help='copy a verified attachment instead of a source file')
    choice = p.add_mutually_exclusive_group()
    choice.add_argument('--copy')
    choice.add_argument('--run')
    p.add_argument('--to')
    p.add_argument('--input')
    p.set_defaults(action=material)
