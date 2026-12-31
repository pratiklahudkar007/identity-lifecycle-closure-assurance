# Identity Lifecycle Closure Assurance

An **independent AI-assisted synthetic technical demonstration** of joiner–mover–leaver (JML) control assurance. It is a companion to the snapshot access-recertification demo but measures a distinct question: does a change event's acknowledged operation prove that the intended state actually exists in each application?

## Run offline

Python 3.12. No credentials, real HR data, remote calls or IAM tenant.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python lifecycle.py
python -m unittest -v
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Change the fixture, seed and closure filter, compare gates, select a case, inspect per-app initial/desired/acknowledged/observed/synthetic actual state and event journal, and download the filtered review evidence. Interactive API reference: /docs.

## Model and architecture

```text
Fictional HR event (event ID, revision, role, approval expiry)
    -> Event journal: deduplication, reject stale revision/collision
    -> desired state by role and approval validity
    -> three isolated MockApp objects (directory, ledger, payments)
    -> mock operation acknowledgements + independent-state-read simulation
    -> acknowledgement-only closure versus read-back gate
    -> actual-state oracle (simulation only)
    -> FastAPI / responsive case drill-down / CSV / benchmark
```

`lifecycle.py` is an in-memory deterministic simulator. The mock application actually mutates its synthetic effective-permission set on successful application and can fail before or after mutation. An ACK without effect, a surviving legacy effective access, and a faulty expired grant are deliberately injected. These are failure fixtures used for evaluation, **not** a recommended grant execution workflow. No network provisioning calls or live writes; not a SCIM implementation. No actual nested directory tree resolution; legacy effective access is simulated as a residual leaf permission after attempted removal. All state is regenerated from seed; no real case or persistent user identity.

The fictional policy:

| role | directory | ledger | payments |
|---|---|---|---|
| AP | active | invoice_submit, vendor_edit | none |
| Treasury | active | none | bank_view; payment_release iff separately approved and unexpired |
| Leaver | none | none | none |

Vendor edit and payment release cannot coexist. An expiry equal to the current minute is expired. An event's generation must increase; duplicate identical ID/payload is ignored; an accepted ID reused for different payload is a collision; stale revisions are rejected. One transport-level duplicate command is simulated and checked against the existing mutation count. In-memory key dedup is not a durable retry protocol. A failed-before-write command is recorded as a timeout and not executed again under the same key by this simulator; actual retry orchestration and durable idempotency would need separate implementation.

## Decision rules

Baseline closes if every app reports ACK. The challenger requires all three app-scoped read-backs to refer to the current revision, have time age between 0 and 5 simulated minutes, and exactly match the desired effective set, with no observed SoD conflict. Evidence is simulated; a fresh but inaccurate read-back can still be wrong. Missing or stale evidence creates a hold even if the actual state happens to be correct. Timeout after a successful mutation can be closed with adequate independent state evidence. A real connector must validate identity/scope, signed or directly queried source, synchronization/receipt semantics and timestamp trust; the mock source here is explicitly assumed in the example.

The oracle uses app actual sets (not acknowledgement or read-back) for comparison; exposed only for teaching. False closure = closes while actual state differs. False hold = holds while actual state matches. The latter is an evidence-control tradeoff, not permission to bypass review. The challenger never executes policy changes, heals accounts or claims an offboarding is complete beyond the synthetic rules.

## Measured benchmark

24 seeds 200–223; each has 24 cases per each of 10 distinct designed fixtures (240 total events per seed, **5,760 fictional lifecycle episodes**). Approval varies pseudorandomly and event minutes vary; outcomes otherwise arise from deterministic injected failure mechanisms, not statistical estimates of real failure prevalence. Each event uses the same operation history for both closure rules.

| Gate | Closed | False closures | False holds |
|---|---:|---:|---:|
| ACK only | 4,608 | 1,728 | 576 |
| Fresh effective read-back | 2,880 | 576 | 1,152 |

3,456 episodes have exact actual desired state and 2,304 do not. The challenger removes 1,152 false closures (66.7% relative to ACK baseline) but still falsely closes **all 576 deliberately misreported read-back episodes**. It holds 576 each of stale/missing-read-back cases even though actual state is correct. With 576 timeout-after-write cases it correctly closes where ACK-only incorrectly holds. In 576 legacy residual access cases, all have excess vendor-edit permission; 460 additionally have genuine simulated SoD conflicts because release approval was present; read-back catches all 576 mismatches. Expired release remains in the actual state for all 576 injected expired-grant episodes and is held. 576 delayed old events were rejected, no additional writes from duplicates. These are designed fixture counts, not empirical IAM efficacy or actual incident findings.

| Fixture | Cases | ACK false close | Read-back false close | Read-back false hold |
|---|---:|---:|---:|---:|
| Clean join / clean mover (combined) | 1,152 | 0 | 0 | 0 |
| Leaver timeout before action | 576 | 0 | 0 | 0 |
| Mover legacy residual access | 576 | 576 | 0 | 0 |
| Leaver timeout after action | 576 | 0 | 0 | 0 |
| Mover stale read-back | 576 | 0 | 0 | 576 |
| Leaver missing read-back | 576 | 0 | 0 | 576 |
| Mover older event arrives | 576 | 0 | 0 | 0 |
| Leaver misreported read-back | 576 | 576 | 576 | 0 |
| Mover expired grant | 576 | 576 | 0 | 0 |

`benchmark.json` contains all per-fixture counts, totals and oracle summary.

## API examples

```bash
curl "http://127.0.0.1:8000/api/cases?seed=200&kind=move_legacy_path&gate=HOLD"
curl "http://127.0.0.1:8000/api/cases?kind=leave_misreported_readback"
curl "http://127.0.0.1:8000/api/export?gate=HOLD"
curl "http://127.0.0.1:8000/api/benchmark"
```

31 unit/API tests cover policy/expiry, revision collision, duplicate key replay, timeout before and after, wrong-source/future read-back, every fixture, benchmark totals, static routes, validation, pagination/filter and CSV. JavaScript syntax checked. Interactive browser QA not performed.

## Production boundaries

Use authoritative HR identity and unique IDs, approved least privilege, role resolution and independent authorization before grant (remove conflicting old privileges first), multi-system transactional/saga compensation, durable events and idempotency keys, bounded retry with independent application read-back and escalation. Expiry must be re-evaluated continuously. Correlated or dishonest source response needs independent control testing; even this gate cannot prove a compromised source. Actual control design must enforce preventive as well as detective safeguards and separately test all relevant applications. This demo is not an IAM provider, penetration tool, production service, compliance certification, or legal assessment. Original synthetic material, dependencies retain their own licenses. **No root license or reuse grant has been issued.**
