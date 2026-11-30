import os
import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone

os.environ['DATABASE_URL'] = 'sqlite://'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.db.database import Base, engine, SessionLocal
from app.db.models import NetworkEvent
from app.api.events import live_summary
from app.api.predict import predict_batch
from app.schemas.prediction import BatchPredictionRequest
from app.api.demo import FLOW_CASES
from app.services.predictor import FEATURES

class LiveFeedTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        self.db = SessionLocal()
    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)
    def event(self, flow_id, seconds, alert=False):
        self.db.add(NetworkEvent(flow_id=flow_id, predicted_class='DoS' if alert else 'Normal',
            confidence=.8, alert=alert, created_at=datetime.now(timezone.utc)-timedelta(seconds=seconds)))
        self.db.commit()
    def test_stale_capture_and_samples_are_excluded(self):
        self.event('capture-live-old-1', 120, True)
        self.event('dataset-attack-1', 0, True)
        result = live_summary(self.db)
        self.assertEqual(result['total'], 0)
        self.assertEqual(result['events'], [])
        self.assertIsNone(result['latest'])
        self.assertIsNotNone(result['last_report_at'])
        self.assertEqual(result['status'], 'Waiting for live traffic')
    def test_recent_capture_is_counted_and_ordered(self):
        self.event('capture-live-new-1', 2, True)
        self.event('capture-live-new-2', 0)
        result = live_summary(self.db)
        self.assertEqual((result['total'], result['flagged']), (2, 1))
        self.assertEqual(result['events'][0]['flow_id'], 'capture-live-new-2')
        self.assertEqual(result['status'], 'AI prediction signal observed')
    def test_normal_predictions_do_not_claim_network_is_normal(self):
        self.event('capture-live-normal-1', 0)
        result = live_summary(self.db)
        self.assertEqual(result['status'], 'Flows received; no non-Normal AI prediction or scan signal')
    def test_dataset_batch_persists_but_does_not_enter_live_feed(self):
        row = next(iter(FLOW_CASES.values()))
        payload = {name: float(row[name]) for name in FEATURES}
        payload['flow_id'] = 'dataset-test'
        request = BatchPredictionRequest(flows=[payload])
        result = predict_batch(request, self.db)
        self.assertEqual(result[0].flow_id, 'dataset-test')
        self.assertEqual(len(predict_batch(request, self.db)), 1)
        self.assertEqual(live_summary(self.db)['total'], 0)

if __name__ == '__main__':
    unittest.main()
