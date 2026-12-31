'use strict';
const $=id=>document.getElementById(id), human=s=>s.replaceAll('_',' '), list=xs=>xs.length?xs.join(', '):'—';
let page=1,active=null,serial=0;
function cell(row,value){const x=document.createElement('td');x.textContent=value;row.append(x);return x}
function table(id,data){const root=$(id);root.replaceChildren();for(const r of data){const tr=document.createElement('tr');for(const v of r)cell(tr,v);root.append(tr)}}
function kpi(label,value){const x=document.createElement('div');x.className='kpi';const b=document.createElement('b');b.textContent=value;const s=document.createElement('span');s.textContent=label;x.append(b,s);return x}
function points(id,xs){$(id).replaceChildren(...xs.map(s=>{const li=document.createElement('li');li.textContent=s;return li}))}
function inspect(c,row){document.querySelectorAll('.selectrow').forEach(r=>r.classList.toggle('selected',r===row));$('case').hidden=false;$('case_title').textContent=c.case_id+' / '+human(c.kind);$('case_meta').textContent='Role '+c.role+' · generation '+c.revision+' · approval '+(c.approval?'recorded':'absent')+' · expiry '+(c.expires>c.now?'future':'elapsed')+' · actual mock writes '+c.writes;
 table('apps',Object.keys(c.target).map(a=>[a,list(c.initial[a]),list(c.target[a]),c.requests[a],c.reads[a]?list(c.reads[a].effective)+' / gen '+c.reads[a].revision+' / '+(c.now-c.reads[a].observed_at)+' min':'missing',list(c.oracle.actual[a])]));
 points('reasons',c.gate.reasons.length?c.gate.reasons:['All recorded source observations satisfy the closure rule.']);
 points('journal',c.events.map(e=>e.event+' · rev '+e.revision+' · '+e.status));
 $('oracle').textContent='Synthetic oracle: '+(c.oracle.complete?'desired state achieved':'effective state differs from intention')+(c.oracle.conflict?' · actual segregation conflict':'')+(c.gate.status==='VERIFIED'&&!c.oracle.complete?' · false closure: reported data does not establish truth.':'');
}
async function load(){const id=++serial;$('status').textContent='Replaying…';$('case').hidden=true;
 try{const params=new URLSearchParams({...active,page:String(page)});const resp=await fetch('/api/cases?'+params);if(!resp.ok)throw Error('Replay failed');const r=await resp.json();if(id!==serial)return;
 const s=r.summary;$('result').hidden=false;$('status').textContent=s.total+' selected fixtures · '+s.stale_events_rejected+' stale events rejected · '+s.duplicate_effects+' duplicate write effects';
 $('kpis').replaceChildren(kpi('Selected cases',s.total),kpi('Actually incomplete (sim)',s.actual_incomplete),kpi('ACK false closes',s.ack_only.false_close),kpi('Read-back false closes',s.readback.false_close));
 table('compare',[['Closed',s.ack_only.closed,s.readback.closed],['False close',s.ack_only.false_close,s.readback.false_close],['False hold',s.ack_only.false_hold,s.readback.false_hold]]);
 const queue=$('queue');queue.replaceChildren();for(const c of r.cases){const tr=document.createElement('tr');tr.className='selectrow';const first=cell(tr,'');const b=document.createElement('button');b.textContent=c.case_id;b.addEventListener('click',()=>inspect(c,tr));first.append(b);cell(tr,human(c.kind));cell(tr,c.baseline);const state=cell(tr,'');const label=document.createElement('span');label.className='badge'+(c.gate.status==='HOLD'?' hold':'');label.textContent=c.gate.status;state.append(label);cell(tr,c.oracle.complete?'Complete':'Incomplete');queue.append(tr);}
 if(r.cases.length)inspect(r.cases[0],queue.firstElementChild);
 $('page').textContent='Page '+page+' / '+Math.max(1,Math.ceil(s.total/r.limit));$('prev').disabled=page<=1;$('next').disabled=page*r.limit>=s.total;$('export').href='/api/export?'+new URLSearchParams(active);
 }catch(e){if(id===serial){$('status').textContent=e.message;$('result').hidden=true}}
}
function submit(){active={seed:$('seed').value,kind:$('kind').value,gate:$('gate').value};page=1;load()}
$('controls').addEventListener('submit',e=>{e.preventDefault();submit()});$('prev').addEventListener('click',()=>{if(page>1){page--;load()}});$('next').addEventListener('click',()=>{page++;load()});
fetch('/api/benchmark').then(r=>{if(!r.ok)throw Error('No benchmark');return r.json()}).then(b=>table('bench',Object.entries(b.by_kind).map(([k,v])=>[human(k),v.total,v.ack_only.false_close,v.readback.false_close,v.readback.false_hold]))).catch(e=>table('bench',[[e.message]]));
submit();
