"""Offline checks; no API calls or database writes."""
import csv
import sys
from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
from scapy.all import PcapReader, PcapWriter
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'backend')]
from tools.scan_detector import PortScanDetector
from tools.flow_adapter import adapt_flow
from app.services.predictor import FEATURES, predict_flow


def main():
    normal = ROOT / 'runtime/live-normal-fixed.pcap'
    scan = ROOT / 'runtime/portscan-validation-fixed.pcap'
    cases = [(normal, 'normal', 'Normal'), (scan, 'portscan', 'PortScan')]
    for pcap, folder, expected in cases:
        detector = PortScanDetector()
        alerts = detector.process_pcap(pcap)
        print(folder, 'behavioral alerts:', len(alerts))
        for alert in alerts:
            print(alert)
        path = ROOT / 'runtime/v3_1_replay' / folder / (pcap.name + '_Flow.csv')
        with path.open(encoding='utf-8-sig', newline='') as f:
            counts = Counter(predict_flow(adapt_flow(row, FEATURES, time_unit='microseconds'))['predicted_class'] for row in csv.DictReader(f))
        print(folder, 'raw AI:', dict(counts), 'expected-label matches:', counts[expected], '/', sum(counts.values()))
        if bool(alerts) != (folder == 'portscan'):
            raise AssertionError('FAIL: behavioral replay')
        else:
            print('PASS: behavioral replay')
    with TemporaryDirectory() as tmp:
        detector = PortScanDetector()
        alerts = []
        with PcapReader(str(scan)) as reader:
            for i, packet in enumerate(reader):
                path = Path(tmp) / f'{i}.pcap'
                with PcapWriter(str(path), sync=True) as writer:
                    writer.write(packet)
                alerts.extend(detector.process_pcap(path))
        print('Cross-batch behavioral alerts:', len(alerts))
        assert len(alerts) == 1, 'Cross-batch replay failed'
        print('PASS cross-batch replay')
    print('Replay only: not independent accuracy validation.')

if __name__ == '__main__':
    main()
