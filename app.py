from pathlib import Path
from typing import Literal
import csv,io,json
from fastapi import FastAPI,Query
from fastapi.responses import FileResponse,HTMLResponse,Response
from lifecycle import corpus,summary
ROOT=Path(__file__).resolve().parent
app=FastAPI(title='Identity Lifecycle Closure Assurance')
Kind=Literal['all','join_clean','move_clean','leave_timeout_before','move_legacy_path','leave_timeout_after','move_stale_readback','leave_missing_readback','move_out_of_order','leave_misreported_readback','move_expired_grant']
Gate=Literal['all','VERIFIED','HOLD']
@app.get('/',response_class=HTMLResponse)
def index():return (ROOT/'index.html').read_text()
@app.get('/style.css')
def css():return FileResponse(ROOT/'style.css',media_type='text/css')
@app.get('/ui.js')
def js():return FileResponse(ROOT/'ui.js',media_type='application/javascript')
@app.get('/api/benchmark')
def benchmark():return json.loads((ROOT/'benchmark.json').read_text())
def select(seed,kind,gate):
    return [x for x in corpus(seed) if (kind=='all' or x['kind']==kind) and (gate=='all' or x['gate']['status']==gate)]
@app.get('/api/cases')
def cases(seed:int=Query(200,ge=0,le=999999),kind:Kind='all',gate:Gate='all',page:int=Query(1,ge=1),limit:int=Query(20,ge=1,le=100)):
    rows=select(seed,kind,gate)
    return {'seed':seed,'summary':summary(rows),'page':page,'limit':limit,'cases':rows[(page-1)*limit:page*limit]}
@app.get('/api/export')
def export(seed:int=Query(200,ge=0,le=999999),kind:Kind='all',gate:Gate='all'):
    out=io.StringIO();w=csv.writer(out)
    w.writerow(['case_id','event_kind','role','ack_gate','readback_gate','reasons','actual_complete_synthetic','actual_sod_conflict_synthetic','event_statuses'])
    for x in select(seed,kind,gate):w.writerow([x['case_id'],x['kind'],x['role'],x['baseline'],x['gate']['status'],' | '.join(x['gate']['reasons']),x['oracle']['complete'],x['oracle']['conflict'],' | '.join(e['status'] for e in x['events'])])
    return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="lifecycle_assurance.csv"'})
