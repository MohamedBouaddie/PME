"""Server1 192.168.99.11 > Programming > main.py > Run."""
import json
from time import sleep, time
from udp import UDPSocket

PORT = 5202
FLOW_WINDOW_S = 30
udp = UDPSocket()
flows = {}


def recevoir(ip, port, data):
    try:
        text = data.decode('utf-8') if isinstance(data, bytes) else str(data)
        message = json.loads(text)
    except Exception:
        return
    if not isinstance(message, dict) or message.get('kind') != 'probe':
        return
    now = time()
    flows[str(ip) + ':' + str(port)] = (now, str(ip))
    expired = [key for key in flows if now - flows[key][0] > FLOW_WINDOW_S]
    for key in expired:
        del flows[key]
    sources = set([flows[key][1] for key in flows])
    reply = dict(kind='echo', session_id=message.get('session_id'),
                 seq=message.get('seq'), source_ip=str(ip), source_port=int(port),
                 active_sources=len(sources), active_udp_flows=len(flows),
                 flow_window_s=FLOW_WINDOW_S)
    if udp.send(ip, int(port), json.dumps(reply)) is False:
        print('Envoi echo refuse localement.')


def cleanUp():
    udp.stop()


def main():
    udp.onReceive(recevoir)
    if not udp.begin(PORT):
        print('ERREUR: port UDP 5202 deja utilise.')
        return
    print('Serveur metrics actif: UDP 5202')
    while True:
        sleep(.05)


if __name__ == '__main__':
    main()
