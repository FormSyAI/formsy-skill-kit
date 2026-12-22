from pathlib import Path
import json
ui=Path(__file__).resolve().parent/'ui'
def page(payload,app):
    def read(n):return (ui/n).read_text()
    data=json.dumps(payload,ensure_ascii=False,default=str).replace('<','\\u003c').replace('>','\\u003e')
    return read('base.html').replace('/*__APP__*/',read('common.js')+app).replace('/*__DATA__*/',data)
def material(w):
    def read(n):return json.loads((w/n).read_text())
    m=read('manifest.json')
    payload=read('audit.json')
    txt={}
    for name,entry in m['files'].items():
        if entry['lines'] is not None:
            txt['source/'+name]=(Path(m['root'])/name).read_bytes().decode()
    for name in ['Checks.lean','lean.log']:
        if (w/name).exists() and payload['stats'].get('lean_cases'):txt[name]=(w/name).read_text()
    payload.update(manifest=dict(files=m['files']),second={x['id']:x['meaning'] for x in read('B.json')['records']},review=read('review.json'),txt=txt)
    return payload
def render(w):
    return page(material(w),(ui/'rules.js').read_text())
