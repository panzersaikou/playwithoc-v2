from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer

from storygraph.fixtures import get_scenario, information_story
from storygraph.llm import Model, ModelUnavailable
from storygraph.model import ValidationError
from storygraph.server import make_handler
from storygraph.service import Service
from storygraph.store import Store, ConflictError


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/"db.sqlite3")
        self.model=Model();self.model.key="";self.model.model=""
        self.service=Service(self.store,self.model)
        self.case=get_scenario("cross_character")
        self.p=self.store.create(self.case["story"])

    def tearDown(self):self.tmp.cleanup()

    def plan(self):
        return self.service.preview(self.p["id"],{"version":1,"target_id":"e1","patch":self.case["patch"]})

    def test_unresolved_revision_cannot_commit(self):
        plan=self.plan()
        with self.assertRaises(ValidationError):self.service.commit(self.p["id"],{"plan_id":plan["plan_id"]})
        self.assertEqual(self.store.get(self.p["id"])["version"],1)

    def test_manual_repairs_commit_atomically(self):
        plan=self.plan()
        p=self.service.commit(self.p["id"],{"plan_id":plan["plan_id"],"repairs":{"e2":{"status":"cancelled"},"e4":{"status":"cancelled"}}})
        self.assertEqual(p["version"],2)
        self.assertEqual(p["metadata"]["text_verification"]["status"],"author_supplied")
        with self.assertRaises(ConflictError):self.service.commit(p["id"],{"plan_id":plan["plan_id"]})

    def test_stale_plan_is_rejected(self):
        plan=self.plan()
        self.store.restore(self.p["id"],1,1)
        with self.assertRaises(ConflictError):self.service.commit(self.p["id"],{"plan_id":plan["plan_id"]})

    def test_wrong_project_plan_is_rejected(self):
        plan=self.plan();other=self.store.create(information_story())
        with self.assertRaises(KeyError):self.service.commit(other["id"],{"plan_id":plan["plan_id"]})

    def test_branch_isolation_and_restore(self):
        branch=self.store.branch(self.p["id"])
        changed=deepcopy(branch["story"]);changed["events"][0]["text"]="Branch text"
        self.store.commit(branch["id"],1,changed,{"operation":"test"})
        self.assertNotEqual(self.store.get(self.p["id"])["story"]["events"][0]["text"],"Branch text")
        restored=self.store.restore(branch["id"],1,2)
        self.assertEqual(restored["version"],3)
        self.assertEqual(restored["story"],branch["story"])

    def test_unconfigured_model_does_not_save_fake_generation(self):
        with self.assertRaises(ModelUnavailable):self.service.generate(self.p["id"],{"version":1,"instruction":"continue"})
        with self.assertRaises(ModelUnavailable):self.service.rewrite(self.p["id"],{"plan_id":self.plan()["plan_id"]})
        self.assertEqual(self.store.get(self.p["id"])["version"],1)

    def test_locked_followup_is_not_silently_modified(self):
        case=get_scenario("locked_outcome");p=self.store.create(case["story"])
        plan=self.service.preview(p["id"],{"version":1,"target_id":"e1","patch":case["patch"]})
        with self.assertRaises(ValidationError):self.service.commit(p["id"],{"plan_id":plan["plan_id"],"repairs":{"e4":{"status":"cancelled"}}})

    def test_generate_schema_validation_with_controlled_provider(self):
        from storygraph.fixtures import event
        calls=[]
        def response(system,data):
            calls.append(data)
            if 'event_id' in data:
                return {"event":event(data['event_id'],data['order'],"天气",["alice"],"workshop","Alice 看着雨。"),"new_characters":[],"new_locations":[]}
            return {"ok":True,"issues":[]}
        self.model.call=response
        p=self.service.generate(self.p["id"],{"version":1,"instruction":"weather"})
        self.assertEqual(len(p["story"]["events"]),5)
        self.assertEqual(len(calls),2)

    def test_failed_text_verification_does_not_save(self):
        from storygraph.fixtures import event
        def response(system,data):
            if 'event_id' in data:
                return {"event":event(data['event_id'],data['order'],"错误",["alice"],"workshop","错误文本"),"new_characters":[],"new_locations":[]}
            return {"ok":False,"issues":["text disagrees with location"]}
        self.model.call=response
        with self.assertRaises(ValidationError):self.service.generate(self.p["id"],{"version":1,"instruction":"continue"})
        self.assertEqual(self.store.get(self.p["id"])["version"],1)

    def test_http_round_trip_and_write_token(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(self.service,'test-token'))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(base+'/api/config') as r: self.assertFalse(json.load(r)['model']['configured'])
            body=json.dumps({'version':1,'target_id':'e1','patch':self.case['patch']}).encode()
            req=urllib.request.Request(base+f'/api/projects/{self.p["id"]}/preview',body,{'Content-Type':'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(req)
            self.assertEqual(e.exception.code,403)
            req.add_header('X-Workspace-Token','test-token')
            with urllib.request.urlopen(req) as r:out=json.load(r)
            self.assertTrue(out['plan_id'])
            self.assertEqual(len([r for r in out['impacts'] if r['mandatory']]),2)
        finally:server.shutdown();server.server_close();thread.join()


if __name__ == '__main__':unittest.main()
