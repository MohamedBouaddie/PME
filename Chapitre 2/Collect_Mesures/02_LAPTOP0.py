"""Laptop0 > Programming > main.py > Run. Un seul collecteur Windows."""
import json
from time import sleep
from udp import UDPSocket
from realudp import RealUDPSocket

SERVER_IP = '192.168.99.11'
SERVER_PORT = 5202
VIRTUAL_PORT = 5201
HOST_PORT = 5203
pt = UDPSocket()
windows = RealUDPSocket()
pending = None


def decode(data):
    text = data.decode('utf-8') if isinstance(data, bytes) else str(data)
    value = json.loads(text)
    return value if isinstance(value, dict) else {}


def local_ip(ip):
    return str(ip).lower() in ('127.0.0.1', '::1', '::ffff:127.0.0.1')


def to_windows(port, message):
    try:
        return windows.send('127.0.0.1', int(port), json.dumps(message)) is not False
    except Exception:
        return False


def depuis_windows(ip, port, data):
    global pending
    if not local_ip(ip):
        return
    try:
        message = decode(data)
    except Exception:
        return
    if message.get('kind') == 'check':
        to_windows(port, dict(kind='ready', token=message.get('token'),
                             destination_ip=SERVER_IP, destination_port=SERVER_PORT))
        return
    sid, seq = message.get('session_id'), message.get('seq')
    if message.get('kind') != 'probe' or not sid:
        return
    sid = str(sid)
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        return
    pending = (sid, seq, int(port))
    try:
        text = data.decode('utf-8') if isinstance(data, bytes) else str(data)
        accepted = pt.send(SERVER_IP, SERVER_PORT, text) is not False
    except Exception:
        accepted = False
    if not accepted:
        to_windows(port, dict(kind='bridge_error', session_id=sid, seq=seq,
                             detail='virtual_send_refused'))


def depuis_serveur(ip, port, data):
    if str(ip) != SERVER_IP or int(port) != SERVER_PORT or pending is None:
        return
    try:
        message = decode(data)
    except Exception:
        return
    sid, seq, target_port = pending
    if message.get('kind') == 'echo' and message.get('session_id') == sid and message.get('seq') == seq:
        to_windows(target_port, message)


def cleanUp():
    pt.stop()
    windows.stop()


def main():
    pt.onReceive(depuis_serveur)
    windows.onReceive(depuis_windows)
    if not pt.begin(VIRTUAL_PORT):
        print('ERREUR: port simule 5201 deja utilise.')
        return
    if not windows.begin(HOST_PORT):
        pt.stop()
        print('ERREUR: port Windows 5203 deja utilise.')
        return
    print('Pont metrics actif: 127.0.0.1:5203 -> 192.168.99.11:5202')
    while True:
        sleep(.05)


if __name__ == '__main__':
    main()
