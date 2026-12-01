import os,sys,unittest,io,tempfile
from pathlib import Path
os.environ['DATABASE_URL']='sqlite://'
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'tools')]
from sqlalchemy import create_engine,text,select,func
from sqlalchemy.orm import sessionmaker
from app.db.database import Base,database_error
from app.db.migrations import upgrade
from app.db.models import NetworkEvent
from app.api.predict import predict_batch
from app.schemas.prediction import BatchPredictionRequest
from app.services.predictor import FEATURES,predict_flows,MODEL_VERSION
from app.api.demo import FLOW_CASES
from flow_adapter import flow_rows,adapt_flow

class RepairTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite://');Base.metadata.create_all(self.engine);self.db=sessionmaker(bind=self.engine)()
    def tearDown(self):self.db.close();self.engine.dispose()
    def payload(self):
        row=next(iter(FLOW_CASES.values()))
        return {'flow_id':'repair-one','provenance':'dataset',**{n:float(row[n]) for n in FEATURES}}
    def test_batch_retry_is_idempotent_and_records_features(self):
        p=self.payload();req=BatchPredictionRequest(flows=[p]);predict_batch(req,self.db);predict_batch(req,self.db)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(NetworkEvent)),1)
        event=self.db.scalar(select(NetworkEvent));self.assertEqual(event.features,{n:p[n] for n in FEATURES})
        self.assertEqual(event.model_version,MODEL_VERSION);self.assertEqual(event.provenance,'dataset')
    def test_conflicting_retry_rolls_back_entire_batch(self):
        from fastapi import HTTPException
        p=self.payload();predict_batch(BatchPredictionRequest(flows=[p]),self.db)
        p['provenance']='synthetic';other=dict(p,flow_id='new')
        with self.assertRaises(HTTPException):predict_batch(BatchPredictionRequest(flows=[p,other]),self.db)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(NetworkEvent)),1)
    def test_migration_preserves_legacy_row_and_is_repeatable(self):
        engine=create_engine('sqlite://')
        with engine.begin() as c:
            c.execute(text('CREATE TABLE network_events (id INTEGER PRIMARY KEY, flow_id VARCHAR(100) UNIQUE, predicted_class VARCHAR(50), confidence FLOAT, source_ip VARCHAR(45), destination_ip VARCHAR(45), source_port INTEGER, destination_port INTEGER, alert BOOLEAN NOT NULL, created_at DATETIME NOT NULL)'))
            c.execute(text("INSERT INTO network_events (flow_id,predicted_class,confidence,alert,created_at) VALUES ('old','Normal',0.8,0,CURRENT_TIMESTAMP)"))
        upgrade(engine,Base.metadata);upgrade(engine,Base.metadata)
        with engine.connect() as c:
            self.assertEqual(c.scalar(text('SELECT COUNT(*) FROM network_events')),1)
            self.assertIsNone(c.scalar(text('SELECT model_version FROM network_events')))
            self.assertEqual(c.scalar(text('SELECT COUNT(*) FROM nids_schema_version')),1)
    def test_duplicate_headers_fail_before_mapping(self):
        with self.assertRaises(ValueError):list(flow_rows(io.StringIO('Flow Duration,Flow Duration\n1,2\n')))
    def test_time_unit_conversion(self):
        self.assertEqual(adapt_flow({'flow_duration':.002},['Flow Duration'],time_unit='seconds')['Flow Duration'],2000)
        self.assertEqual(adapt_flow({'Flow Duration':2000},['Flow Duration'],time_unit='microseconds')['Flow Duration'],2000)
    def test_finite_values_and_batch_consistency(self):
        row=self.payload();one=predict_flows([row])[0];many=predict_flows([row,row]);self.assertEqual(one,many[0]);self.assertEqual(many[0],many[1])
        self.assertAlmostEqual(sum(one['probabilities'].values()),1,places=5)
        for invalid in [float('nan'),float('inf'),True]:
            with self.assertRaises(ValueError):predict_flows([{**row,FEATURES[0]:invalid}])
    def test_sanitized_database_error(self):
        result=database_error(Exception('password=secret db.example refused'))
        self.assertNotIn('secret',str(result));self.assertNotIn('db.example',str(result))
    def test_schema_error_action(self):
        self.assertEqual(database_error(Exception('no such column: new'))['state'],'schema_mismatch')
    def test_explicit_model_default(self):self.assertEqual(MODEL_VERSION,'v2')

class ApiRepairTests(unittest.TestCase):
    def test_api_ingestion_pagination_details_and_review(self):
        from fastapi.testclient import TestClient
        from sqlalchemy.pool import StaticPool
        from app.main import app
        from app.api.events import get_db
        engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
        Base.metadata.create_all(engine)
        sessions=sessionmaker(bind=engine)
        def dependency():
            with sessions() as db:yield db
        app.dependency_overrides[get_db]=dependency
        try:
            with TestClient(app,base_url='http://localhost') as client:
                row=next(iter(FLOW_CASES.values()))
                payload={'flow_id':'api-test','provenance':'dataset',**{n:float(row[n]) for n in FEATURES}}
                self.assertEqual(client.post('/api/predict',json=payload).status_code,200)
                self.assertEqual(client.post('/api/predict',json=payload).status_code,200)
                events=client.get('/api/events?provenance=dataset').json();self.assertEqual(len(events),1)
                self.assertEqual(client.get('/api/events?offset=1').json(),[])
                detail=client.get('/api/events/'+str(events[0]['id'])).json();self.assertEqual(len(detail['features']),len(FEATURES))
                response=client.patch('/api/events/'+str(events[0]['id'])+'/review',json={'status':'reviewed_benign'})
                self.assertEqual(response.status_code,200)
                self.assertEqual(client.get('/api/events/live').json()['total'],0)
                self.assertEqual(client.get('/api/model').json()['class_count'],12)
                self.assertEqual(client.get('/api/context-assessments').status_code,404)
        finally:
            app.dependency_overrides.clear();engine.dispose()

class CaptureRecoveryTests(unittest.TestCase):
    def test_stuck_worker_is_terminated_after_drain_deadline(self):
        import time
        from unittest.mock import patch
        from app.api import capture

        class Worker:
            pid=12345
            returncode=None
            def poll(self):return self.returncode
            def terminate(self):self.terminated=True
            def wait(self,timeout=None):self.returncode=-15;return self.returncode
            def kill(self):self.returncode=-9

        with tempfile.TemporaryDirectory() as folder:
            process=Worker();marker=Path(folder)/'stop-worker';marker.touch()
            old=(capture.worker,capture.stop_file,capture.stop_requested_at)
            try:
                capture.worker=process;capture.stop_file=marker
                capture.stop_requested_at=time.monotonic()-capture.STOP_DRAIN_TIMEOUT-1
                with patch.object(capture.os,'name','posix'):
                    capture._force_stop_after_deadline(process,marker)
                self.assertTrue(process.terminated)
                self.assertEqual(process.returncode,-15)
                self.assertTrue(marker.exists())
            finally:
                capture.worker,capture.stop_file,capture.stop_requested_at=old

if __name__=='__main__':unittest.main()
