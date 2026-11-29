
from collections import defaultdict
from heapq import heappush, heappop
from scapy.all import PcapReader, IP, IPv6, TCP, Dot1Q, Ether, IPv6ExtHdrHopByHop, IPv6ExtHdrDestOpt, IPv6ExtHdrRouting, Loopback, CookedLinux


class PortScanDetector:

    def __init__(self, window_seconds=30, min_ports=5):
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")

        if min_ports < 2:
            raise ValueError("min_ports must be at least 2")

        self.window_seconds = window_seconds
        self.min_ports = min_ports

        self.connections = {}
        self.attempts = defaultdict(dict)
        self.last_alert = {}
        self.expiry_queue = []
        self.latest_timestamp = 0.0
        self.sequence = 0

    def _expire(self, timestamp):
        cutoff = timestamp - self.window_seconds

        while self.expiry_queue:
            seen, _, key = self.expiry_queue[0]

            if seen >= cutoff:
                break

            heappop(self.expiry_queue)

            connection = self.connections.get(key)

            if connection is None:
                continue

            if connection["started"] != seen:
                continue

            del self.connections[key]

            pair = (key[0], key[2])
            ports = self.attempts.get(pair)

            if ports is not None:
                port = key[3]
                keys = ports.get(port)

                if keys is not None:
                    keys.discard(key)

                    if not keys:
                        del ports[port]

                if not ports:
                    del self.attempts[pair]
                    self.last_alert.pop(pair, None)

    def _register(self, key, timestamp, tcp):
        existing = self.connections.get(key)

        if existing is not None:
            if existing["syn_sequence"] == int(tcp.seq):
                return

        connection = {
            "started": timestamp,
            "syn_sequence": int(tcp.seq),
            "syn_ack": False,
            "established": False,
            "reset": False,
            "finished": False,
            "payload_bytes": 0
        }

        self.connections[key] = connection

        pair = (key[0], key[2])
        ports = self.attempts[pair]

        ports.setdefault(key[3], set()).add(key)

        self.sequence += 1

        heappush(
            self.expiry_queue,
            (timestamp, self.sequence, key)
        )

    def _evaluate(self, pair, timestamp):
        ports = self.attempts.get(pair, {})

        if len(ports) < self.min_ports:
            return None

        suspicious_ports = []
        rejected_ports = []
        payload_ports = []

        for port, keys in ports.items():
            observations = [
                self.connections[key]
                for key in keys
                if key in self.connections
            ]

            if not observations:
                continue

            has_payload = any(
                c["payload_bytes"] > 0
                for c in observations
            )

            rejected = any(
                c["reset"] and c["payload_bytes"] == 0
                for c in observations
            )

            closed_without_payload = any(
                c["finished"]
                and c["payload_bytes"] == 0
                for c in observations
            )

            if has_payload:
                payload_ports.append(port)

            elif rejected or closed_without_payload:
                suspicious_ports.append(port)

                if rejected:
                    rejected_ports.append(port)

        if len(suspicious_ports) < self.min_ports:
            return None

        previous = self.last_alert.get(pair)

        if previous is not None:
            if timestamp - previous < self.window_seconds:
                return None

        self.last_alert[pair] = timestamp

        return {
            "type": "Suspected Port Scan",
            "source_ip": pair[0],
            "destination_ip": pair[1],
            "distinct_ports": len(suspicious_ports),
            "destination_ports": sorted(suspicious_ports),
            "window_seconds": self.window_seconds,
            "timestamp": timestamp,
            "detection_method": "behavioral",
            "evidence": {
                "observed_ports": len(ports),
                "rejected_ports": sorted(rejected_ports),
                "payload_ports": sorted(payload_ports),
                "closed_or_rejected_ports": sorted(
                    suspicious_ports
                )
            }
        }

    def process_pcap(self, pcap_path):
        alerts = []

        with PcapReader(str(pcap_path)) as packets:
            for packet in packets:

                # Follow the outer network header, not a quoted or tunneled TCP packet.
                ip = packet
                while isinstance(ip, (Ether, Dot1Q, Loopback, CookedLinux)):
                    ip = ip.payload
                if not isinstance(ip, (IP, IPv6)):
                    continue
                if isinstance(ip, IP) and (ip.frag or ip.flags.MF):
                    continue
                tcp = ip.payload
                while isinstance(tcp, (IPv6ExtHdrHopByHop, IPv6ExtHdrDestOpt, IPv6ExtHdrRouting)):
                    tcp = tcp.payload
                if not isinstance(tcp, TCP):
                    continue

                flags = int(tcp.flags)
                timestamp = float(packet.time)

                self.latest_timestamp = max(
                    self.latest_timestamp,
                    timestamp
                )

                if (
                    timestamp
                    < self.latest_timestamp - self.window_seconds
                ):
                    continue

                self._expire(self.latest_timestamp)

                syn = bool(flags & 0x02)
                ack = bool(flags & 0x10)
                rst = bool(flags & 0x04)
                fin = bool(flags & 0x01)

                key = (
                    ip.src,
                    int(tcp.sport),
                    ip.dst,
                    int(tcp.dport)
                )

                reverse_key = (
                    ip.dst,
                    int(tcp.dport),
                    ip.src,
                    int(tcp.sport)
                )

                if syn and not ack:
                    self._register(key, timestamp, tcp)
                    continue

                if key in self.connections:
                    original_key = key
                    reverse = False

                elif reverse_key in self.connections:
                    original_key = reverse_key
                    reverse = True

                else:
                    continue

                connection = self.connections[original_key]

                if syn and ack and reverse:
                    connection["syn_ack"] = True

                if (
                    ack and not syn and not reverse
                    and connection["syn_ack"]
                ):
                    connection["established"] = True

                if rst and (reverse or connection["syn_ack"]):
                    connection["reset"] = True

                if fin and connection["established"]:
                    connection["finished"] = True

                connection["payload_bytes"] += len(
                    bytes(tcp.payload)
                )

                pair = (
                    original_key[0],
                    original_key[2]
                )

                alert = self._evaluate(
                    pair,
                    self.latest_timestamp
                )

                if alert is not None:
                    alerts.append(alert)

        return alerts


def detect_port_scans(
    pcap_path,
    window_seconds=30,
    min_ports=5
):
    detector = PortScanDetector(
        window_seconds=window_seconds,
        min_ports=min_ports
    )

    return detector.process_pcap(pcap_path)
