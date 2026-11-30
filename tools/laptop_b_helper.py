"""Double-click on laptop B, paste A's pairing link, then use website buttons.
Only fixed, bounded inert scenarios targeting the paired private IPv4 host run.
No shell commands, remote payload execution, or arbitrary target jobs.
"""
import ipaddress
import json
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

ALLOWED = {'Reconnaissance', 'Backdoor', 'Exploits', 'Shellcode', 'Worms', 'Generic'}


def run_job(job, target, cancelled):
    scenario = job.get('scenario')
    ports = job.get('ports', [])
    if job.get('target') != target or scenario not in ALLOWED or not 1 <= len(ports) <= 6:
        raise ValueError('Invalid paired job')
    if any(type(p) is not int or not 1024 <= p <= 65535 for p in ports):
        raise ValueError('Invalid test ports')
    deadline = time.monotonic() + 30
    sent = 0
    def check():
        if cancelled.is_set() or time.monotonic() >= deadline:
            raise RuntimeError('Test cancelled or time limit reached')
    if scenario == 'Generic':
        if job.get('udp_port') not in ports:
            raise ValueError('Invalid UDP port')
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(1)
            sock.connect((target, job['udp_port']))
            for _ in range(12):
                check()
                sock.send(b'NIDS-INERT-BLOCK-'*8)
                if sock.recv(128) != b'NIDS UDP ACK':
                    raise RuntimeError('UDP acknowledgement mismatch')
                sent += 1
                time.sleep(.1)
    elif scenario in ('Reconnaissance', 'Worms'):
        for _ in range(2 if scenario == 'Worms' else 1):
            for port in ports:
                check()
                with socket.create_connection((target, port), timeout=1):
                    sent += 1
                time.sleep(.08)
    else:
        payload = {'Backdoor': b'LAB STATUS (NOT A COMMAND)\n',
                   'Shellcode': b'INERT BINARY TEST\x00\x01\x02'*12,
                   'Exploits': b'INERT-LENGTH-TEST:' + b'A'*2000}[scenario]
        with socket.create_connection((target, ports[0]), timeout=2) as sock:
            sock.settimeout(2)
            if b'NIDS LAB READY' not in sock.recv(128):
                raise RuntimeError('Unexpected target banner')
            for _ in range(6):
                check()
                sock.sendall(payload)
                if b'ACK' not in sock.recv(128):
                    raise RuntimeError('Target did not acknowledge data')
                sent += 1
                time.sleep(.2)
    return f'{sent} bounded exchanges completed on B. Await captured model results.'


def main():
    link = input('Paste the full pairing link shown on laptop A: ').strip()
    parsed = urllib.parse.urlsplit(link)
    target = parsed.hostname
    address = ipaddress.ip_address(target)
    token = urllib.parse.parse_qs(parsed.fragment).get('key', [''])[0]
    if parsed.scheme != 'http' or address.version != 4 or not address.is_private or address.is_unspecified or not token:
        raise ValueError('Expected A private IPv4 HTTP pairing link')
    base = f'http://{parsed.netloc}'
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def api(path, data=None):
        request = urllib.request.Request(base+path, data=None if data is None else json.dumps(data).encode(),
            headers={'Authorization': 'Bearer '+token, 'Content-Type': 'application/json'})
        with opener.open(request, timeout=5) as response:
            return json.load(response)
    api('/config')
    webbrowser.open(link)
    print('Paired. Use the website buttons. Close this window or press Ctrl+C to disconnect.')
    active = None
    cancelled = threading.Event()
    def execute(job):
        error, report = '', ''
        try:
            report = run_job(job, target, cancelled)
        except Exception as exc:
            error = str(exc)
        try:
            api('/helper/result', {'id':job['id'], 'report':report, 'error':error})
        except Exception as exc:
            print('Could not report completion:', type(exc).__name__)
    try:
        while True:
            try:
                reply = api('/helper/job')
                if active and not active.is_alive():
                    active = None
                if active:
                    runs = api('/runs')['runs']
                    if not any(r['state']=='running' and r['mode']=='helper' for r in runs):
                        cancelled.set()
                if reply['job'] and active is None:
                    cancelled.clear()
                    active = threading.Thread(target=execute, args=(reply['job'],), daemon=True)
                    active.start()
            except urllib.error.HTTPError as exc:
                if exc.code == 403:
                    raise RuntimeError('Lab session ended. Restart helper with the new link.') from exc
                print('Connection error:', exc.code)
            except (OSError, TimeoutError):
                cancelled.set()
                print('A is unavailable; retrying…')
            time.sleep(1)
    finally:
        cancelled.set()
        if active:
            active.join(timeout=4)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Disconnected.')
    except Exception as exc:
        print(type(exc).__name__+': '+str(exc))
        input('Press Enter to close.')
