import os
import sys
import json
import socket
import threading
import time
import unittest
import urllib.request
import urllib.error
from datetime import timedelta
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ['DATABASE_URL'] = 'sqlite://'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from app.api.lab import Lab, HTTPServer, handler_type, LabError, utcnow
from app.api.demo import DemoPage
from app.db.database import Base
from app.db.models import NetworkEvent
from laptop_b_helper import run_job

class LabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.sessions = sessionmaker(bind=cls.engine)
    def setUp(self):
        self.server = HTTPServer(('127.0.0.1',0),handler_type(DemoPage))
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.lab = Lab('127.0.0.1',self.base,self.sessions)
        self.server.lab = self.lab
        threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.05},daemon=True).start()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def tearDown(self):
        self.lab.close(); self.server.shutdown(); self.server.server_close()
        with self.sessions() as db:
            db.query(NetworkEvent).delete(); db.commit()
    def request(self, path, body=None, token=None, base=None, headers=None, method=None):
        req=urllib.request.Request((base or self.base)+path, data=body,
            headers={'Authorization':'Bearer '+(token or self.lab.token),**(headers or {})},method=method)
        try:
            with self.opener.open(req,timeout=8) as res:
                return res.status,json.load(res)
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code,json.load(exc)
    def test_pairing_and_validation(self):
        self.assertEqual(self.request('/config',token='bad')[0],403)
        self.assertEqual(len(self.request('/config')[1]['scenarios']),12)
        self.assertEqual(self.request('/runs',b'[]')[0],400)
        self.assertEqual(self.request('/runs',b'{"scenario":"unknown"}')[0],400)
        self.assertEqual(self.request('/runs',b'{"scenario":"Generic"}')[0],409)
    def test_http_routes_auth_and_limits(self):
        run=self.lab.create('Normal','127.0.0.1'); v=run.view(True)
        status,data=self.request('/',token=run.token,base=v['url'])
        self.assertEqual(status,200)
        self.assertEqual(self.request('/',token='wrong',base=v['url'])[0],403)
        for password,expected in [('incorrect',401),(self.lab.password,200)]:
            body=urllib.parse.urlencode({'username':'lab-user','password':password}).encode()
            self.assertEqual(self.request('/login',body,run.token,v['url'])[0],expected)
        self.assertEqual(self.request('/search?q=%27%20OR%201%3D1',token=run.token,base=v['url'])[1]['results'],[])
        self.assertEqual(self.request('/api/upload',b'abc',run.token,v['url'])[1]['received_bytes'],3)
        self.assertEqual(self.request('/api/upload',headers={'Transfer-Encoding':'chunked'},token=run.token,base=v['url'],method='POST')[0],413)
        self.assertEqual(self.request('/unknown',token=run.token,base=v['url'])[0],404)
        self.assertGreater(run.requests,0)
    def test_all_helper_services(self):
        self.lab.helpers['127.0.0.1']=time.monotonic()
        for scenario in ['Reconnaissance','Backdoor','Exploits','Shellcode','Worms','Generic']:
            with self.subTest(scenario=scenario):
                self.lab.helpers['127.0.0.1']=time.monotonic()
                run=self.lab.create(scenario,'127.0.0.1')
                report=run_job(run.view(True),'127.0.0.1',threading.Event())
                self.assertIn('completed',report)
                self.assertGreater(run.requests,0)
                run.finish()
    def test_cancel_closes_services_and_rejects_other_client(self):
        run=self.lab.create('Normal','127.0.0.1')
        port=run.services[0].server_port
        with self.assertRaises(LabError): self.lab.owned(run.id,'127.0.0.2')
        status,result=self.request('/stop',json.dumps({'id':run.id}).encode())
        self.assertEqual((status,result['state']),(200,'cancelled'))
        with self.assertRaises(OSError): socket.create_connection(('127.0.0.1',port),timeout=.2)
    def test_result_matching_excludes_dataset_stale_and_other_peers(self):
        run=self.lab.create('Normal','127.0.0.1'); port=run.services[0].server_port
        run.peers.add((45678,port))
        rows=[('capture-live-valid',45678,utcnow()),('dataset-test',45678,utcnow()),
              ('capture-live-other',45679,utcnow()),('capture-live-stale',45678,run.started-timedelta(minutes=1))]
        with self.sessions() as db:
            for flow_id,source_port,created in rows:
                db.add(NetworkEvent(flow_id=flow_id,source_ip='127.0.0.1',destination_ip='127.0.0.1',source_port=source_port,destination_port=port,predicted_class='Normal',confidence=.9,alert=False,created_at=created))
            db.commit()
        run.refresh_predictions()
        self.assertEqual([p['flow_id'] for p in run.predictions],['capture-live-valid'])
    def test_helper_job_claimed_once(self):
        self.request('/helper/job')
        run=self.lab.create('Generic','127.0.0.1')
        self.assertEqual(self.request('/helper/job')[1]['job']['id'],run.id)
        self.assertIsNone(self.request('/helper/job')[1]['job'])
        self.request('/stop',json.dumps({'id':run.id}).encode())
    def test_timeout(self):
        run=self.lab.create('Normal','127.0.0.1'); run.deadline=time.monotonic()-1
        deadline=time.monotonic()+3
        while not run.finished and time.monotonic()<deadline: time.sleep(.05)
        self.assertEqual(run.state,'timed_out')
    def test_helper_refuses_unpaired_target(self):
        with self.assertRaises(ValueError):
            run_job({'scenario':'Generic','target':'8.8.8.8','ports':[9001]},'127.0.0.1',threading.Event())

if __name__=='__main__': unittest.main(verbosity=2)
