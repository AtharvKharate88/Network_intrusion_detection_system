import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from scapy.all import Ether, Dot1Q, IP, IPv6, TCP, Raw, wrpcap
from scan_detector import PortScanDetector

class DetectionTests(unittest.TestCase):
    def test_protocols(self):
        for version in (4, 6):
            for vlan in (False, True):
                for benign in (False, True):
                    with self.subTest(version=version, vlan=vlan, benign=benign), TemporaryDirectory() as tmp:
                        net = IP if version == 4 else IPv6
                        a,b = ('192.0.2.1','192.0.2.2') if version == 4 else ('2001:db8::1','2001:db8::2')
                        packets=[]
                        def add(src,dst,tcp,payload=False):
                            p=Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")
                            if vlan: p=p/Dot1Q(vlan=10)
                            p=p/net(src=src,dst=dst)/tcp
                            if payload: p=p/Raw(b'hello')
                            p.time=1000+len(packets)*0.01
                            packets.append(p)
                        for i in range(5):
                            sport,dport=40000+i,8000+i
                            add(a,b,TCP(sport=sport,dport=dport,flags='S',seq=100))
                            if benign:
                                add(b,a,TCP(sport=dport,dport=sport,flags='SA',seq=200,ack=101))
                                add(a,b,TCP(sport=sport,dport=dport,flags='A',seq=101,ack=201),True)
                                add(a,b,TCP(sport=sport,dport=dport,flags='FA',seq=106,ack=201))
                            else:
                                add(b,a,TCP(sport=dport,dport=sport,flags='RA',ack=101))
                        detector=PortScanDetector(); alerts=[]
                        for i,p in enumerate(packets):
                            path=Path(tmp)/f'{i}.pcap'
                            wrpcap(str(path),[p])
                            alerts.extend(detector.process_pcap(path))
                        self.assertEqual(len(alerts),0 if benign else 1)
                        if alerts: self.assertEqual(alerts[0]['distinct_ports'],5)

if __name__=='__main__': unittest.main()
