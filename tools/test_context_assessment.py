import unittest
from context_assessment import assess_scan

class AssessmentTests(unittest.TestCase):
    def test_correlation(self):
        alert = dict(source_ip='a', destination_ip='b', destination_ports=[1,2,3,4,5])
        raw = dict(source_ip='a', destination_ip='b', destination_port=2, predicted_class='Reconnaissance')
        other = dict(raw, destination_ip='c')
        result = assess_scan(alert, [raw, other])
        self.assertEqual(result['assessment'], 'PortScan')
        self.assertEqual(result['same_batch_ai_candidates'], [raw])
        self.assertTrue(result['ai_agrees_on_attack'])
        self.assertFalse(result['ai_agrees_on_type'])
        self.assertEqual(raw['predicted_class'], 'Reconnaissance')
        self.assertFalse(assess_scan(alert, [])['ai_agrees_on_attack'])
        self.assertTrue(assess_scan(alert, [dict(raw, predicted_class='PortScan')])['ai_agrees_on_type'])

if __name__ == '__main__':
    unittest.main()
