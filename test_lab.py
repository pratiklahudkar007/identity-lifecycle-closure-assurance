import unittest,csv,io
from lifecycle import Event,Journal,MockApp,desired,simulate,gate,corpus,summary,benchmark,APPS
from fastapi.testclient import TestClient
from app import app

class TestPolicy(unittest.TestCase):
    def test_join(self):self.assertEqual(desired('AP')['ledger'],['invoice_submit','vendor_edit'])
    def test_leave(self):self.assertTrue(all(not x for x in desired('Leaver').values()))
    def test_approval(self):self.assertNotIn('payment_release',desired('Treasury',100,False,110)['payments'])
    def test_expiry(self):self.assertNotIn('payment_release',desired('Treasury',100,True,100)['payments'])
    def test_active(self):self.assertIn('payment_release',desired('Treasury',100,True,101)['payments'])
    def test_invalid(self):
        with self.assertRaises(ValueError):desired('Unknown')
    def test_journal(self):
        j=Journal();e=Event('x',2,'AP')
        self.assertEqual(j.accept(e),'accepted');self.assertEqual(j.accept(e),'duplicate')
        self.assertEqual(j.accept(Event('x',3,'Leaver')),'id_collision')
        self.assertEqual(j.accept(Event('late',1,'Leaver')),'stale_revision');self.assertEqual(j.latest,2)
    def test_idempotency(self):
        a=MockApp('ledger',[]);self.assertEqual(a.apply('token',['vendor_edit']),'ack')
        self.assertEqual(a.apply('token',['vendor_edit']),'idempotent_replay')
        self.assertEqual(a.apply('token',[]),'id_collision');self.assertEqual(a.writes,1)
    def test_timeout_before_after(self):
        a=MockApp('ledger',['vendor_edit']);self.assertEqual(a.apply('t',[],'timeout_before'),'timeout');self.assertEqual(a.actual,['vendor_edit'])
        self.assertEqual(a.apply('t2',[],'timeout_after'),'timeout');self.assertEqual(a.actual,[])
    def test_wrong_app(self):
        t=desired('Leaver');r={a:dict(app=a,revision=2,observed_at=100,effective=[]) for a in APPS}
        self.assertEqual(gate(t,r,2,100)['status'],'VERIFIED')
        r['payments']['app']='ledger';self.assertEqual(gate(t,r,2,100)['status'],'HOLD')
    def test_future(self):
        t=desired('Leaver');r={a:dict(app=a,revision=2,observed_at=101,effective=[]) for a in APPS}
        self.assertEqual(gate(t,r,2,100)['status'],'HOLD')
class TestFixtures(unittest.TestCase):
    def check(self,k,base,read,truth):
        r=simulate('A',k);self.assertEqual((r['baseline'],r['gate']['status'],r['oracle']['complete']),(base,read,truth));return r
    def test_join(self):self.check('join_clean','CLOSED','VERIFIED',True)
    def test_move(self):self.check('move_clean','CLOSED','VERIFIED',True)
    def test_before(self):self.check('leave_timeout_before','HOLD','HOLD',False)
    def test_after(self):self.check('leave_timeout_after','HOLD','VERIFIED',True)
    def test_legacy(self):
        r=self.check('move_legacy_path','CLOSED','HOLD',False)
        self.assertTrue(r['oracle']['conflict']);self.assertIn('observed separation-of-duties conflict',r['gate']['reasons'])
    def test_stale(self):self.check('move_stale_readback','CLOSED','HOLD',True)
    def test_missing(self):self.check('leave_missing_readback','CLOSED','HOLD',True)
    def test_untrustworthy(self):self.check('leave_misreported_readback','CLOSED','VERIFIED',False)
    def test_expired(self):self.check('move_expired_grant','CLOSED','HOLD',False)
    def test_late(self):
        r=self.check('move_out_of_order','CLOSED','VERIFIED',True)
        self.assertEqual(r['late_event'],'stale_revision');self.assertEqual(r['writes'],r['writes_before_duplicate'])
    def test_pair_count(self):
        x=corpus(200);self.assertEqual(x,corpus(200));self.assertEqual(len(x),240)
        self.assertEqual(summary(x)['readback']['false_close'],24)
    def test_benchmark(self):
        b=benchmark(2);self.assertEqual(b['cases'],480);self.assertEqual(b['overall']['ack_only']['false_close'],144)
        self.assertEqual(b['overall']['readback']['false_close'],48);self.assertEqual(b['overall']['duplicate_effects'],0)
class TestAPI(unittest.TestCase):
    c=TestClient(app)
    def test_home(self):self.assertIn("Approved isn't",self.c.get('/').text)
    def test_assets(self):
        for p in ['/ui.js','/style.css','/docs']:self.assertEqual(self.c.get(p).status_code,200)
    def test_validation(self):
        for q in ['seed=-1','page=0','limit=101','kind=bad','gate=bad']:self.assertEqual(self.c.get('/api/cases?'+q).status_code,422)
    def test_paging(self):
        a=self.c.get('/api/cases?limit=10&page=1').json();b=self.c.get('/api/cases?limit=10&page=2').json()
        self.assertEqual(len(a['cases']),10);self.assertEqual(a['summary'],b['summary'])
        self.assertNotEqual(a['cases'][0]['case_id'],b['cases'][0]['case_id'])
    def test_filter(self):
        r=self.c.get('/api/cases?kind=move_legacy_path&gate=HOLD').json()
        self.assertEqual(r['summary']['total'],24);self.assertTrue(all(x['gate']['status']=='HOLD' for x in r['cases']))
    def test_empty(self):self.assertEqual(self.c.get('/api/cases?kind=move_clean&gate=HOLD').json()['summary']['total'],0)
    def test_export(self):
        r=self.c.get('/api/cases?kind=leave_timeout_after').json();rows=list(csv.DictReader(io.StringIO(self.c.get('/api/export?kind=leave_timeout_after').text)))
        self.assertEqual(len(rows),r['summary']['total']);self.assertEqual(rows[0]['case_id'],r['cases'][0]['case_id'])
    def test_saved_bench(self):self.assertEqual(self.c.get('/api/benchmark').json()['cases'],5760)
if __name__=='__main__':unittest.main()
