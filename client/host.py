"""Launch Codex from the target directory with a fresh, per-workspace inventory."""
import base64
import json
import os
from pathlib import Path
import sys
import time
import route


def option():
    try:
        skills = [{k:s.get(k) for k in ('name','enabled','scope','path')}
                  for s in route.discover() if s['name'] in (route.NAME,route.OLD)]
    except Exception:
        skills = None
    value = dict(cwd=str(Path.cwd()), ts=time.time(), skills=skills)
    blob = base64.b64encode(json.dumps(value).encode()).decode()
    return 'shell_environment_policy.set.FORMSY_HOST_INVENTORY="'+blob+'"'


if __name__ == '__main__':
    os.execvp('codex', ['codex', '-c', option(), *sys.argv[1:]])
