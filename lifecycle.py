"""Deterministic, fictional identity lifecycle simulator. No real IAM connection."""
from dataclasses import dataclass
from collections import Counter
import random,json
from pathlib import Path

APPS=('directory','ledger','payments')
KIND=('join_clean','move_clean','leave_timeout_before','move_legacy_path','leave_timeout_after',
      'move_stale_readback','leave_missing_readback','move_out_of_order','leave_misreported_readback','move_expired_grant')
EMPTY={a:[] for a in APPS}

def desired(role,now=100,approved=False,expires=0):
    if role not in ('AP','Treasury','Leaver'):raise ValueError('Unknown role')
    target={a:[] for a in APPS}
    if role!='Leaver':target['directory']=['active']
    if role=='AP':target['ledger']=['invoice_submit','vendor_edit']
    if role=='Treasury':target['payments']=['bank_view']+(['payment_release'] if approved and now<expires else [])
    return target

def frozen(xs):return sorted(set(xs))

@dataclass(frozen=True)
class Event:
    id:str
    revision:int
    role:str
    approved:bool=False
    expires:int=0

class Journal:
    """Serialized per-identity event acceptance; duplicates versus ID collision."""
    def __init__(self):
        self.latest=0; self.events={}; self.log=[]
    def accept(self,event):
        if event.id in self.events:
            state='duplicate' if self.events[event.id]==event else 'id_collision'
        elif event.revision<=self.latest:state='stale_revision'
        else:
            self.events[event.id]=event;self.latest=event.revision;state='accepted'
        self.log.append(dict(event=event.id,revision=event.revision,role=event.role,status=state))
        return state

class MockApp:
    def __init__(self,name,initial):
        self.name=name;self.actual=frozen(initial);self.keys={};self.writes=0
    def apply(self,key,target,fault='ok'):
        if fault not in ('ok','no_effect','timeout_before','timeout_after','retained_role','expired_grant'):raise ValueError('Unknown fault')
        target=frozen(target); payload=(tuple(target),fault)
        if key in self.keys:
            return 'idempotent_replay' if self.keys[key]==payload else 'id_collision'
        self.keys[key]=payload
        if fault=='timeout_before':return 'timeout'
        if fault=='no_effect':return 'ack'
        previous=self.actual.copy();self.writes+=1
        self.actual=target
        if fault=='retained_role' and 'vendor_edit' in previous:
            self.actual=frozen(target+['vendor_edit'])
        if fault=='expired_grant':self.actual=frozen(target+['payment_release'])
        return 'timeout' if fault=='timeout_after' else 'ack'
    def readback(self,revision,now,fault='ok',prior=None,target=None):
        if fault=='missing':return None
        return dict(app=self.name,revision=revision-1 if fault=='stale' else revision,
                    observed_at=now-30 if fault=='stale' else now,
                    effective=frozen(prior if fault=='stale' else target if fault=='misreport' else self.actual),
                    source='mock application state')

def gate(target,reads,revision,now):
    reasons=[];observed={}
    for app in APPS:
        row=reads.get(app)
        if row is None:reasons.append(f'{app}: no independent read-back');continue
        if row.get('app')!=app or row['revision']!=revision or not 0<=now-row['observed_at']<=5:
            reasons.append(f'{app}: stale or wrong-generation read-back');continue
        observed[app]=frozen(row['effective'])
        if observed[app]!=frozen(target[app]):
            extra=sorted(set(observed[app])-set(target[app]));missing=sorted(set(target[app])-set(observed[app]))
            reasons.append(f'{app}: excess {extra}; missing {missing}')
    if 'vendor_edit' in observed.get('ledger',[]) and 'payment_release' in observed.get('payments',[]):
        reasons.append('observed separation-of-duties conflict')
    return {'status':'HOLD' if reasons else 'VERIFIED','reasons':reasons}

def simulate(case_id,kind,now=100,approved=True):
    if kind not in KIND:raise ValueError('Unknown kind')
    role='AP' if kind=='join_clean' else 'Leaver' if kind.startswith('leave') else 'Treasury'
    initial_role='Leaver' if role=='AP' else 'AP' if role=='Treasury' else 'Treasury'
    initial=desired(initial_role,now,True,now+20)
    # Expired approved grants are intentionally excluded from desired state.
    expiry=now-1 if kind=='move_expired_grant' else now+20
    event=Event(case_id+'-r2',2,role,approved,expiry)
    journal=Journal();journal.accept(Event(case_id+'-r1',1,initial_role));journal.accept(event)
    target=desired(role,now,approved,expiry)
    apps={a:MockApp(a,initial[a]) for a in APPS}
    faults={a:'ok' for a in APPS};rf={a:'ok' for a in APPS}
    if kind=='leave_timeout_before':faults['payments']='timeout_before'
    if kind=='move_legacy_path':faults['ledger']='retained_role'
    if kind=='leave_timeout_after':faults['payments']='timeout_after'
    if kind=='move_stale_readback':rf['ledger']='stale'
    if kind=='leave_missing_readback':rf['payments']='missing'
    if kind=='leave_misreported_readback':faults['payments']='no_effect';rf['payments']='misreport'
    if kind=='move_expired_grant':faults['payments']='expired_grant'
    # Mock execution is deliberately fallible; it is not a recommended live grant protocol.
    requests={}
    for a in APPS:
        key=f'{event.id}:{a}'
        requests[a]=apps[a].apply(key,target[a],faults[a])
    # Explicit duplicate event and a delayed older revision cannot mutate current state.
    duplicate=journal.accept(event)
    duplicate_writes=sum(x.writes for x in apps.values())
    replay=journal.accept(Event(case_id+'-late',1,initial_role)) if kind=='move_out_of_order' else 'not_arrived'
    # Optional transport-level duplicate of one successful command, no extra mutations.
    if kind=='move_out_of_order':
        apps['directory'].apply(f'{event.id}:directory',target['directory'])
    reads={a:apps[a].readback(event.revision,now,rf[a],initial[a],target[a]) for a in APPS}
    actual={a:apps[a].actual for a in APPS}
    oracle=all(frozen(actual[a])==frozen(target[a]) for a in APPS)
    baseline='CLOSED' if all(v=='ack' for v in requests.values()) else 'HOLD'
    proof=gate(target,reads,event.revision,now)
    return dict(case_id=case_id,kind=kind,role=role,now=now,revision=2,approval=approved,expires=expiry,
        initial=initial,target=target,requests=requests,reads=reads,
        baseline=baseline,gate=proof,events=journal.log,duplicate=duplicate,late_event=replay,
        writes=sum(x.writes for x in apps.values()),writes_before_duplicate=duplicate_writes,
        oracle={'actual':actual,'complete':oracle,'conflict':'vendor_edit' in actual['ledger'] and 'payment_release' in actual['payments']})

def corpus(seed,n_per_kind=24):
    rng=random.Random(seed);items=[]
    for i in range(n_per_kind):
        for j,k in enumerate(KIND):
            items.append(simulate(f'J{seed:06d}-{i:03d}-{j:02d}',k,now=rng.randint(100,10000),approved=rng.random()<.8))
    rng.shuffle(items);return items

def summary(items):
    n=len(items);complete=sum(x['oracle']['complete'] for x in items)
    out={'total':n,'actual_complete':complete,'actual_incomplete':n-complete,'actual_sod_conflicts':sum(x['oracle']['conflict'] for x in items)}
    for name,closed in [('ack_only',lambda x:x['baseline']=='CLOSED'),('readback',lambda x:x['gate']['status']=='VERIFIED')]:
        out[name]={'closed':sum(closed(x) for x in items),'false_close':sum(closed(x) and not x['oracle']['complete'] for x in items),
            'false_hold':sum(not closed(x) and x['oracle']['complete'] for x in items)}
    out['duplicate_effects']=sum(x['writes']!=x['writes_before_duplicate'] for x in items)
    out['stale_events_rejected']=sum(x['late_event']=='stale_revision' for x in items)
    return out

def benchmark(seeds=24):
    items=[x for s in range(200,200+seeds) for x in corpus(s)]
    return {'seeds':seeds,'cases':len(items),'overall':summary(items),'by_kind':{k:summary([x for x in items if x['kind']==k]) for k in KIND}}

if __name__=='__main__':
    Path(__file__).with_name('benchmark.json').write_text(json.dumps(benchmark(),indent=2)+'\n')
