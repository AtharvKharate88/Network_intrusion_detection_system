"""Bounded LAN lab. Scenario names never enter model inference.

Each run owns a target port and records actual peer tuples. Only capture-live
predictions with those tuples can become live test results.
"""
import hashlib
import hmac
import json
import secrets
import socket
import socketserver
import sqlite3
import threading
import time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from sqlalchemy import and_, or_, select
from app.db.database import SessionLocal, database_error
from app.db.models import NetworkEvent, VerificationRecord
from app.services.predictor import CLASS_NAMES

SCENARIOS = {
    'Normal': ('browser', 'Normal browsing and a successful test login'),
    'BruteForce': ('browser', 'One rejected and one accepted disposable-account login; not credential guessing'),
    'WebAttack': ('browser', 'Inert query probes; no SQL or script execution'),
    'DoS': ('browser', 'Five sequential application requests; not a DoS attack'),
    'Fuzzers': ('browser', 'Valid and invalid JSON parser fixtures; not confirmed fuzzing'),
    'Analysis': ('browser', 'HTTP method and response inspection'),
    'Reconnaissance': ('helper', 'Reachability of six run-owned services; not reconnaissance ground truth'),
    'Backdoor': ('helper', 'Inert TCP acknowledgement check; no command semantics'),
    'Exploits': ('helper', 'Oversized inert frames; no exploitation'),
    'Shellcode': ('helper', 'Inert binary transfer; no executable payload'),
    'Worms': ('helper', 'Run-owned TCP reachability; no propagation or worm evidence'),
    'Generic': ('helper', 'Fixed-block UDP exchanges; no cryptographic attack'),
}
MAX_BODY = 256 * 1024


def utcnow():
    return datetime.now(timezone.utc)


class BoundedThreads:
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class HTTPServer(BoundedThreads, ThreadingHTTPServer):
    pass


class TCPServer(BoundedThreads, socketserver.ThreadingTCPServer):
    pass


class UDPServer(BoundedThreads, socketserver.ThreadingUDPServer):
    pass


class LabError(Exception):
    def __init__(self, message, code=400):
        self.code = code
        super().__init__(message)


class Run:
    def __init__(self, lab, scenario, client):
        self.lab, self.scenario, self.client = lab, scenario, client
        self.id = uuid4().hex
        self.started = utcnow()
        self.deadline = time.monotonic() + 45
        self.lock = threading.RLock()
        self.stopped = threading.Event()
        self.services = []
        self.peers = set()
        self.requests = self.received_bytes = 0
        self.errors = []
        self.application_evidence = []
        self.authenticated = False
        self.state = 'running' if SCENARIOS[scenario][0] == 'browser' else 'queued'
        self.finished = None
        self.predictions = []
        self.last_query = 0
        self.query_lock = threading.Lock()
        self.helper_report = None
        self.closed = False
        self.token = secrets.token_urlsafe(24)
        self.claimed = False
        self.udp_port = None
        try:
            if SCENARIOS[scenario][0] == 'browser':
                self.add(HTTPServer, TargetHandler)
            elif scenario == 'Generic':
                self.udp_port = self.add(UDPServer, UDPHandler).server_address[1]
            else:
                for _ in range(6 if scenario in ('Reconnaissance', 'Worms') else 1):
                    self.add(TCPServer, TCPHandler)
        except Exception:
            self.close()
            raise

    def add(self, server_type, handler):
        server = None
        # A documented bounded range allows a narrow LAN firewall rule. Do not
        # reuse a port within a lab session while old captures may be draining.
        for port in range(20000, 20448):
            if port in self.lab.used_ports:
                continue
            try:
                server = server_type((self.lab.address, port), handler)
            except OSError:
                continue
            self.lab.used_ports.add(port)
            break
        if server is None:
            raise OSError('No free lab target port in 20000-20447')
        server.run = self
        self.services.append(server)
        threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .1}, daemon=True).start()
        return server

    def observe(self, client, local_port, size=0):
        with self.lock:
            if client[0] != self.client or self.stopped.is_set():
                return False
            if self.requests >= 256:
                return False
            self.peers.add((client[1], local_port))
            self.requests += 1
            self.received_bytes += size
            return True

    def finish(self, state='awaiting_capture'):
        with self.lock:
            if self.finished:
                return
            self.state = state
            self.finished = utcnow()
            self.stopped.set()
        self.close()
        self.lab.journal(self)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
        for service in self.services:
            service.shutdown()
            service.server_close()

    def refresh_predictions(self):
        if time.monotonic() - self.last_query < 5 or not self.peers:
            return
        if not self.query_lock.acquire(False):
            return
        try:
            self.last_query = time.monotonic()
            with self.lock:
                peers = list(self.peers)
            ports = [s.server_address[1] for s in self.services]
            # Receipt time allows extraction delay; peer tuple excludes other runs.
            statement = select(NetworkEvent).where(
                NetworkEvent.flow_id.startswith('capture-live-'),
                NetworkEvent.created_at >= self.started,
                NetworkEvent.created_at <= (self.finished or utcnow()) + timedelta(minutes=5),
                or_(and_(NetworkEvent.source_ip == self.client,
                         NetworkEvent.destination_ip == self.lab.address,
                         NetworkEvent.destination_port.in_(ports)),
                    and_(NetworkEvent.destination_ip == self.client,
                         NetworkEvent.source_ip == self.lab.address,
                         NetworkEvent.source_port.in_(ports))),
            ).order_by(NetworkEvent.id.desc()).limit(1000)
            found = []
            with self.lab.session_factory() as db:
                for event in db.scalars(statement):
                    forward = (event.source_port, event.destination_port) in peers
                    reverse = (event.destination_port, event.source_port) in peers
                    if not (forward or reverse):
                        continue
                    found.append(dict(flow_id=event.flow_id, predicted_class=event.predicted_class,
                                      confidence=event.confidence, alert=event.alert))
            with self.lock:
                changed = self.predictions != found
                self.predictions = found
                self.errors = [e for e in self.errors if not e.startswith('Prediction lookup failed:')]
                if found and self.state == 'awaiting_capture':
                    self.state = 'completed'
            if changed:
                self.lab.journal(self)
        except Exception as exc:
            with self.lock:
                message = 'Prediction lookup failed: ' + database_error(exc)['message']
                if message not in self.errors:
                    self.errors.append(message)
        finally:
            self.query_lock.release()

    def view(self, include_token=False):
        with self.lock:
            expected = self.scenario
            labels = sorted({p['predicted_class'] for p in self.predictions})
            if expected not in CLASS_NAMES:
                detection = 'unsupported model label'
            elif not labels:
                detection = 'waiting for captured predictions'
            elif expected in labels:
                detection = 'expected model label appeared on a matching live flow; this is not detection validation'
            else:
                detection = 'expected label ' + expected + '; matching live flow labels: ' + ', '.join(labels)
            result = dict(id=self.id, scenario=expected, client=self.client,
                          started_at=self.started.isoformat(), state=self.state,
                          mode=SCENARIOS[expected][0], requests=self.requests,
                          received_bytes=self.received_bytes, errors=list(self.errors),
                          capture='flows observed' if labels else 'not yet verified',
                          detection=detection, predictions=list(self.predictions),
                          helper_report=self.helper_report,
                          application_evidence=list(self.application_evidence),
                          same_machine=self.client == self.lab.address,
                          model_supported=expected in CLASS_NAMES,
                          verification_mode='live application verification' if expected == 'Normal' else 'safe security-control / transport verification',
                          ground_truth='No attack ground truth: selected category is evaluation metadata only',
                          persisted_event_count=len(self.predictions),
                          ports=[s.server_address[1] for s in self.services], udp_port=self.udp_port,
                          expired=self.finished is not None and (utcnow()-self.finished).total_seconds() > 120)
            if include_token:
                result.update(token=self.token, target=self.lab.address,
                              url=f'http://{self.lab.address}:{self.services[0].server_address[1]}')
            return result


class TargetHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'  # Complete flows instead of indefinitely reused browser connections.

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def log_message(self, *_):
        pass

    def reply(self, code, data):
        run = self.server.run
        with run.lock:
            if self.client_address[0] == run.client and self.command != 'OPTIONS':
                run.application_evidence.append(dict(timestamp=utcnow().isoformat(), remote_address=self.client_address[0],
                    source_port=self.client_address[1], destination_port=self.server.server_port,
                    method=self.command, endpoint=urlsplit(self.path).path, response_status=code,
                    outcome='accepted' if code < 400 else 'rejected'))
                run.application_evidence = run.application_evidence[-256:]
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Access-Control-Allow-Origin', self.server.run.lab.origin)
        self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, HEAD, OPTIONS')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(raw)

    def authorized(self):
        run = self.server.run
        return (self.client_address[0] == run.client and not run.stopped.is_set()
                and hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + run.token))

    def do_OPTIONS(self):
        if self.headers.get('Origin') != self.server.run.lab.origin:
            return self.reply(403, {'error': 'Origin not allowed'})
        self.reply(200, {'methods': ['GET', 'POST', 'HEAD', 'OPTIONS']})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.authorized():
            return self.reply(403, {'error': 'Run authorization required'})
        run = self.server.run
        if not run.observe(self.client_address, self.server.server_port):
            return self.reply(429, {'error': 'Run limit reached'})
        path = urlsplit(self.path)
        if path.path == '/':
            return self.reply(200, {'status': 'online', 'service': 'NIDS test target'})
        if path.path == '/profile':
            return self.reply(200 if run.authenticated else 401, {'username': 'lab-user' if run.authenticated else None})
        if path.path == '/search':
            q = parse_qs(path.query).get('q', [''])[0][:256]
            with run.lab.db_lock:
                if run.stopped.is_set():
                    return self.reply(409, {'error': 'Run stopped'})
                rows = run.lab.db.execute('SELECT username FROM users WHERE username LIKE ?', ('%'+q[:32]+'%',)).fetchall()
            return self.reply(200, {'query': q, 'results': [row[0] for row in rows]})
        self.reply(404, {'error': 'Unknown test route'})

    def do_POST(self):
        if not self.authorized():
            return self.reply(403, {'error': 'Run authorization required'})
        length = self.headers.get('Content-Length', '')
        if self.headers.get('Transfer-Encoding') or not length.isdecimal():
            return self.reply(413, {'error': 'Body must have a length at most 256 KiB'})
        if int(length) > MAX_BODY:
            self.rfile.read(min(int(length), MAX_BODY + 1))
            return self.reply(413, {'error': 'Body must have a length at most 256 KiB'})
        body = self.rfile.read(int(length))
        if len(body) != int(length):
            return self.reply(400, {'error': 'Incomplete request'})
        run = self.server.run
        if not run.observe(self.client_address, self.server.server_port, len(body)):
            return self.reply(429, {'error': 'Run limit reached'})
        if self.path == '/logout':
            run.authenticated = False
            return self.reply(200, {'authenticated': False})
        if self.path == '/api/validate':
            try:
                value = json.loads(body)
                valid = isinstance(value, dict) and isinstance(value.get('message'), str) and len(value['message']) <= 128
            except (ValueError, UnicodeError):
                valid = False
            return self.reply(200 if valid else 422, {'valid': valid})
        if self.path == '/api/upload':
            return self.reply(200, {'received_bytes': len(body), 'parsed': True})
        if self.path == '/login':
            values = parse_qs(body.decode('utf-8', errors='replace'))
            username = values.get('username', [''])[0][:128]
            password = values.get('password', [''])[0][:256]
            with run.lab.db_lock:
                if run.stopped.is_set():
                    return self.reply(409, {'error': 'Run stopped'})
                row = run.lab.db.execute('SELECT password_hash FROM users WHERE username=?', (username,)).fetchone()
            good = bool(row and hmac.compare_digest(row[0], run.lab.password_hash(password)))
            run.authenticated = good
            return self.reply(200 if good else 401, {'authenticated': good})
        self.reply(404, {'error': 'Unknown test route'})


class TCPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        run = self.server.run
        if not run.observe(self.client_address, self.server.server_address[1]):
            return
        self.request.settimeout(2)
        try:
            if run.scenario in ('Reconnaissance', 'Worms'):
                return  # Payload-free connection closure for scan evidence.
            self.request.sendall(b'NIDS LAB READY\n')
            for _ in range(8):
                if run.stopped.is_set():
                    break
                data = self.request.recv(4096)
                if not data:
                    break
                with run.lock:
                    run.received_bytes += len(data)
                self.request.sendall(b'ACK (inert data; no command execution)\n')
        except (OSError, TimeoutError):
            pass


class UDPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        run = self.server.run
        if len(data) <= 4096 and run.observe(self.client_address, self.server.server_address[1], len(data)):
            sock.sendto(b'NIDS UDP ACK', self.client_address)


class Lab:
    def __init__(self, address, origin, session_factory=SessionLocal):
        self.address, self.origin = address, origin
        self.session_factory = session_factory
        self.token = secrets.token_urlsafe(32)
        self.expires_at = utcnow() + timedelta(minutes=30)
        self.lock = threading.RLock()
        self.db_lock = threading.Lock()
        self.runs = {}
        self.used_ports = set()
        self.helpers = {}
        self.revoked_clients = set()
        self.stop_event = threading.Event()
        self.password = secrets.token_urlsafe(12)
        self.salt = secrets.token_bytes(16)
        self.db = sqlite3.connect(':memory:', check_same_thread=False)
        self.db.execute('CREATE TABLE users (username TEXT PRIMARY KEY, password_hash TEXT)')
        self.db.execute('INSERT INTO users VALUES (?,?)', ('lab-user', self.password_hash(self.password)))
        self.db.commit()
        self.journal_path = Path(__file__).resolve().parents[3] / 'runtime' / 'lab' / (uuid4().hex + '.jsonl')
        self.journal_lock = threading.Lock()
        threading.Thread(target=self.maintain, daemon=True).start()

    def password_hash(self, value):
        return hashlib.pbkdf2_hmac('sha256', value.encode(), self.salt, 100000).hex()

    def create(self, scenario, client):
        if scenario not in SCENARIOS:
            raise LabError('Unknown scenario')
        with self.lock:
            if utcnow() >= self.expires_at:
                raise LabError('Pairing expired. Restart the lab on A.', 403)
            if len(self.runs) >= 64:
                raise LabError('Session limit reached. Stop and restart the test page.', 409)
            if any(not r.finished for r in self.runs.values()):
                raise LabError('Another run is active. Stop it or wait for completion.', 409)
            if SCENARIOS[scenario][0] == 'helper' and time.monotonic()-self.helpers.get(client, 0) > 8:
                raise LabError('Start the paired helper on laptop B first.', 409)
            run = Run(self, scenario, client)
            self.runs[run.id] = run
            return run

    def owned(self, run_id, client):
        with self.lock:
            run = self.runs.get(run_id)
        if run is None or run.client != client:
            raise LabError('Run not found for this client', 404)
        return run

    def maintain(self):
        while not self.stop_event.wait(.5):
            with self.lock:
                runs = list(self.runs.values())
            for run in runs:
                if not run.finished and time.monotonic() >= run.deadline:
                    run.finish('timed_out')
                elif run.state == 'awaiting_capture' and run.finished and (utcnow()-run.finished).total_seconds() > 300:
                    run.state = 'timed_out'
                    self.journal(run)

    def journal(self, run):
        try:
            with self.journal_lock:
                self.journal_path.parent.mkdir(parents=True, exist_ok=True)
                with self.journal_path.open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(run.view())+'\n')
            with self.session_factory() as db:
                db.merge(VerificationRecord(run_id=run.id, data=run.view(), updated_at=utcnow()))
                db.commit()
        except Exception:
            with run.lock:
                message = 'Verification persistence unavailable; local journal may still contain evidence'
                if message not in run.errors:
                    run.errors.append(message)

    def summaries(self, client=None):
        with self.lock:
            runs = list(self.runs.values())[-20:]
        return [r.view() for r in reversed(runs) if client is None or r.client == client]

    def close(self):
        if self.stop_event.is_set():
            return
        self.stop_event.set()
        with self.lock:
            runs = list(self.runs.values())
        for run in runs:
            run.finish('cancelled')
        with self.db_lock:
            self.db.close()


def handler_type(base_handler):
    """Keep recorded flow/PCAP compatibility without mixing it into live results."""
    class ControlHandler(base_handler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, *_):
            pass

        def json_reply(self, code, value):
            self.reply(code, json.dumps(value), 'application/json')

        def authorized(self):
            return (self.client_address[0] not in self.server.lab.revoked_clients
                    and utcnow() < self.server.lab.expires_at and not self.server.lab.stop_event.is_set()
                    and hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer '+self.server.lab.token))

        def do_GET(self):
            path = urlsplit(self.path)
            if path.path == '/':
                return self.reply(200, Path(__file__).with_name('lab.html').read_text(encoding='utf-8'), 'text/html; charset=utf-8')
            if path.path == '/helper.py':
                return self.reply(200, (Path(__file__).resolve().parents[3]/'tools/laptop_b_helper.py').read_text(encoding='utf-8'), 'text/x-python')
            if not self.authorized():
                return self.json_reply(403, {'error': 'Open the full pairing link displayed on A.'})
            lab, client = self.server.lab, self.client_address[0]
            if path.path == '/config':
                from app.api.demo import FLOW_CASES, CASES
                return self.json_reply(200, dict(scenarios=[dict(name=k, mode=v[0], description=v[1], verified=False, model_supported=k in CLASS_NAMES) for k,v in SCENARIOS.items()],
                    classes=CLASS_NAMES, client=client, target=lab.address, same_machine=client == lab.address, expires_at=lab.expires_at.isoformat(), datasets=[dict(id=k, label=v['sample_label']) for k,v in FLOW_CASES.items()],
                    replays=list(CASES), username='lab-user', password=lab.password,
                    helper_connected=time.monotonic()-lab.helpers.get(client, 0)<8))
            if path.path == '/runs':
                # A bounded background refresh avoids tying up control requests on a slow DB.
                with lab.lock:
                    own_runs = [r for r in lab.runs.values() if r.client == client][-20:]
                for run in own_runs:
                    if run.peers and time.monotonic()-run.last_query >= 5:
                        threading.Thread(target=run.refresh_predictions, daemon=True).start()
                return self.json_reply(200, {'runs': lab.summaries(client), 'helper_connected': time.monotonic()-lab.helpers.get(client, 0)<8})
            if path.path == '/verdict':
                try:
                    run = lab.owned(parse_qs(path.query).get('id', [''])[0], client)
                    run.refresh_predictions()
                    return self.json_reply(200, run.view())
                except LabError as exc:
                    return self.json_reply(exc.code, {'error': str(exc)})
            if path.path == '/helper/job':
                with lab.lock:
                    lab.helpers[client] = time.monotonic()
                    for run in lab.runs.values():
                        if run.client == client and run.state == 'queued' and not run.claimed:
                            run.claimed = True
                            run.state = 'running'
                            return self.json_reply(200, {'job': run.view(True)})
                return self.json_reply(200, {'job': None})
            return self.json_reply(404, {'error': 'Unknown route'})

        def do_POST(self):
            if not self.authorized():
                return self.json_reply(403, {'error': 'Pairing required'})
            origin = self.headers.get('Origin')
            if origin is not None and origin != self.server.lab.origin:
                return self.json_reply(403, {'error': 'Origin not allowed'})
            if self.path == '/':
                # Legacy dataset and PCAP form submission. Its original origin
                # check is preserved; the new UI uses fetch with the session key.
                return super().do_POST()
            size = self.headers.get('Content-Length', '')
            if not size.isdecimal() or int(size)>4096 or self.headers.get('Transfer-Encoding'):
                return self.json_reply(413, {'error': 'Invalid request size'})
            try:
                data = json.loads(self.rfile.read(int(size)))
                if not isinstance(data, dict):
                    raise LabError('Expected JSON object')
                lab, client = self.server.lab, self.client_address[0]
                if self.path == '/disconnect':
                    for run in list(lab.runs.values()):
                        if run.client == client:
                            run.finish('cancelled')
                    lab.revoked_clients.add(client)
                    return self.json_reply(200, {'state': 'disconnected', 'message': 'Restart the lab on A to pair this client again.'})
                if self.path == '/runs':
                    return self.json_reply(201, lab.create(data.get('scenario'), client).view(True))
                if self.path in ('/finish', '/stop', '/helper/result'):
                    run = lab.owned(data.get('id'), client)
                    if self.path == '/helper/result':
                        run.helper_report = str(data.get('report', ''))[:500]
                    if data.get('error'):
                        run.errors.append(str(data['error'])[:500])
                    run.finish('cancelled' if self.path == '/stop' else 'failed' if data.get('error') else 'awaiting_capture')
                    return self.json_reply(200, run.view())
                return self.json_reply(404, {'error': 'Unknown route'})
            except (ValueError, TypeError):
                return self.json_reply(400, {'error': 'Invalid JSON'})
            except LabError as exc:
                return self.json_reply(exc.code, {'error': str(exc)})
            except OSError as exc:
                return self.json_reply(503, {'error': 'Could not open target service: '+type(exc).__name__})
    return ControlHandler
