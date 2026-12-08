"""Collecte de metriques uniquement. Python Windows 3.10+, aucune dependance pip."""

import argparse

import csv

import ipaddress

import json

import math

import os

import re

import shutil

import socket

import statistics

import tempfile

import time

import uuid

from collections import deque

from datetime import datetime, timezone

from pathlib import Path

ROOT = Path(__file__).resolve().parent

FIELDS = ['run_id', 'timestamp', 'probe_id', 'source_ip', 'destination_ip', 'status',
    'device_id', 'interface_id', 'window_probes', 'window_duration_s', 'window_ready',
    'packets_sent', 'packets_received', 'latency_avg_ms', 'latency_min_ms',
    'latency_max_ms', 'latency_p95_ms', 'rtt_variation_ms', 'packet_loss_pct',
    'availability_pct', 'probe_failure_pct', 'bridge_failure_count',
    'probe_bytes_sent', 'probe_bytes_received', 'probe_offered_mbps', 'probe_received_mbps',
    'active_sources', 'active_udp_flows', 'flow_window_s',
    'interface_rx_mbps', 'interface_tx_mbps', 'interface_rx_pps', 'interface_tx_pps',
    'rx_utilization_pct', 'tx_utilization_pct', 'link_utilization_pct',
    'link_capacity_mbps', 'capacity_source', 'interface_up',
    'interface_capture_timestamp', 'interface_age_s', 'interface_interval_s',
    'interface_rate_valid', 'input_errors_delta', 'output_errors_delta', 'output_drops_delta',
    'cpu_pct', 'memory_pct', 'active_connections', 'connections_scope', 'capture_method', 'module_status', 'quality_flags']

COUNTERS = ('rx_bytes', 'tx_bytes', 'rx_packets', 'tx_packets', 'input_errors', 'output_errors', 'output_drops')

def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')

def epoch(text):
    value = datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    if value.tzinfo is None:
        raise ValueError('Horodatage sans fuseau interdit.')
    return value.timestamp()

def numeric(value, name='valeur', low=None, high=None):
    if value is None or value == '':
        return None
    result = float(value)
    if not math.isfinite(result) or (low is not None and result < low) or (high is not None and result > high):
        raise ValueError(name + ' : nombre invalide ou hors limites.')
    return result

def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='session_', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def read_settings():
    cfg = json.loads((ROOT/'parametres.json').read_text(encoding='utf-8-sig'))
    ipaddress.IPv4Address(cfg['server_ip'])
    for name in ('server_port', 'bridge_port', 'collector_port'):
        value = numeric(cfg[name], name, 1024, 65535)
        if value is None or int(value) != value:
            raise ValueError(name + ' : entier requis.')
    for name in ('link_capacity_mbps', 'capture_max_age_s', 'capture_max_interval_s'):
        if numeric(cfg[name], name, .001) is None:
            raise ValueError(name + ' manquant.')
    cfg.setdefault('device_name', 'Multilayer Switch0')
    cfg.setdefault('module_wait_s', 45)
    if cfg['interface_id'] != 'FastEthernet0/2':
        raise ValueError('Ce module est prevu pour FastEthernet0/2.')
    return cfg

def wait_message(sock, address, deadline, accept):
    while time.perf_counter() < deadline:
        sock.settimeout(max(.001, deadline-time.perf_counter()))
        try:
            payload, source = sock.recvfrom(65535)
        except (socket.timeout, ConnectionResetError):
            return None
        if time.perf_counter() > deadline:
            return None
        if source != address:
            continue
        try:
            message = json.loads(payload.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(message, dict) and accept(message):
            return message, len(payload)
    return None

def check_bridge(sock, cfg, timeout):
    address = ('127.0.0.1', int(cfg['bridge_port']))
    token = uuid.uuid4().hex
    sock.sendto(json.dumps(dict(kind='check', token=token)).encode(), address)
    received = wait_message(sock, address, time.perf_counter()+timeout,
                            lambda m: m.get('kind') == 'ready' and m.get('token') == token)
    if not received:
        return False
    answer = received[0]
    if answer.get('destination_ip') != cfg['server_ip'] or answer.get('destination_port') != cfg['server_port']:
        raise ValueError('Destination du pont differente de parametres.json.')
    return True

def percentile95(values):
    if not values:
        return None
    values = sorted(values)
    position = .95*(len(values)-1)
    a = int(position)
    b = min(a+1, len(values)-1)
    return values[a]+(position-a)*(values[b]-values[a])

def probe_metrics(observations):
    rtts = [r['rtt_ms'] for r in observations if r['status'] == 'echo']
    echoes = len(rtts)
    timeouts = sum(r['status'] == 'path_timeout' for r in observations)
    bridge_errors = sum(r['status'] in ('bridge_timeout', 'bridge_send_error') for r in observations)
    count = len(observations)
    duration = max(.000000001, observations[-1]['end']-observations[0]['start'])
    sent = sum(r['sent'] for r in observations)
    received = sum(r['received'] for r in observations)
    denominator = echoes+timeouts
    return dict(window_probes=count, window_duration_s=duration,
                packets_sent=count, packets_received=echoes,
                latency_avg_ms=statistics.mean(rtts) if rtts else None,
                latency_min_ms=min(rtts) if rtts else None,
                latency_max_ms=max(rtts) if rtts else None, latency_p95_ms=percentile95(rtts),
                rtt_variation_ms=statistics.mean(abs(b-a) for a,b in zip(rtts,rtts[1:])) if len(rtts)>1 else None,
                packet_loss_pct=100*timeouts/denominator if denominator else None,
                availability_pct=100*echoes/denominator if denominator else None,
                probe_failure_pct=100*(count-echoes)/count, bridge_failure_count=bridge_errors,
                probe_bytes_sent=sent, probe_bytes_received=received,
                probe_offered_mbps=sent*8/duration/1e6, probe_received_mbps=received*8/duration/1e6)

def parse_interface(text, cfg):
    match = re.search(r'^\s*([A-Za-z][A-Za-z0-9/.:_-]+) is (up|down|administratively down), line protocol is (up|down)', text, re.M | re.I)
    if not match or match.group(1).lower() != cfg['interface_id'].lower():
        raise ValueError('Sortie incorrecte: copier show interfaces '+cfg['interface_id']+' depuis '+cfg['device_id']+'.')
    prompt = re.search(r'(?m)^\s*([A-Za-z0-9_.-]+)#\s*show\s+int', text)
    if prompt and prompt.group(1) != cfg['device_id']:
        raise ValueError('Mauvais equipement: '+prompt.group(1))
    result = dict(interface_up=int(match.group(2).lower()=='up' and match.group(3).lower()=='up'))
    for direction, prefix in [('input','rx'), ('output','tx')]:
        found = re.search(r'(\d+)\s+packets\s+'+direction+r',\s*(\d+)\s+bytes', text, re.I)
        if not found:
            raise ValueError('Compteurs '+direction+' absents. Aucune valeur inventee.')
        result[prefix+'_packets'] = int(found.group(1))
        result[prefix+'_bytes'] = int(found.group(2))
    for name, pattern in [('input_errors',r'(\d+)\s+input errors'),
                          ('output_errors',r'(\d+)\s+output errors'),
                          ('output_drops',r'Total output drops:\s*(\d+)')]:
        found = re.search(pattern,text,re.I)
        result[name] = int(found.group(1)) if found else None
    speed = re.search(r'(?:Full|Half)[ -]duplex,\s*(\d+(?:\.\d+)?)\s*(Gb/s|Mb/s|Kb/s)', text, re.I)
    if speed:
        factor = {'gb/s':1000, 'mb/s':1, 'kb/s':.001}[speed.group(2).lower()]
        result.update(link_capacity_mbps=float(speed.group(1))*factor, capacity_source='cli_speed')
    else:
        result.update(link_capacity_mbps=cfg['link_capacity_mbps'], capacity_source='nominale_declaree')
    return result

def capture_metrics(records, run_id, at, cfg):
    records = sorted((r for r in records if r['run_id']==run_id and epoch(r['timestamp'])<=at), key=lambda r:epoch(r['timestamp']))
    if not records:
        return {}, ['interface_non_relevee']
    current = records[-1]
    age = at-epoch(current['timestamp'])
    out = dict(interface_capture_timestamp=current['timestamp'], interface_age_s=age,
               link_capacity_mbps=current['link_capacity_mbps'], capacity_source=current['capacity_source'],
               interface_rate_valid=0)
    if age > cfg['capture_max_age_s']:
        return out, ['capture_interface_ancienne']
    for name in ('interface_up','cpu_pct','memory_pct','active_connections','connections_scope'):
        out[name] = current.get(name)
    if len(records)<2:
        return out, ['deux_captures_necessaires']
    previous = records[-2]
    duration = epoch(current['timestamp'])-epoch(previous['timestamp'])
    out['interface_interval_s'] = duration
    if duration<=0 or duration>cfg['capture_max_interval_s']:
        return out, ['intervalle_captures_invalide']
    if current['link_capacity_mbps'] != previous['link_capacity_mbps']:
        return out, ['capacite_changee']
    differences = {k:current[k]-previous[k] if current.get(k) is not None and previous.get(k) is not None else None for k in COUNTERS}
    if any(v is not None and v<0 for v in differences.values()):
        return out, ['compteur_reinitialise_ou_wrap']
    out.update(interface_rx_mbps=differences['rx_bytes']*8/duration/1e6,
               interface_tx_mbps=differences['tx_bytes']*8/duration/1e6,
               interface_rx_pps=differences['rx_packets']/duration,
               interface_tx_pps=differences['tx_packets']/duration)
    for name in ('input_errors','output_errors','output_drops'):
        out[name+'_delta'] = differences[name]
    capacity = current['link_capacity_mbps']
    if capacity<=0:
        return out, ['capacite_invalide']
    out['rx_utilization_pct'] = 100*out['interface_rx_mbps']/capacity
    out['tx_utilization_pct'] = 100*out['interface_tx_mbps']/capacity
    out['link_utilization_pct'] = max(out['rx_utilization_pct'],out['tx_utilization_pct'])
    if out['link_utilization_pct']>100.01:
        return out, ['utilisation_superieure_capacite']
    out['interface_rate_valid'] = 1
    out['capture_method'] = current.get('capture_method', 'inconnue')
    return out, []

def prepare_excel_csv(path, fields):
    """Ajoute l'indication de separateur Excel, sans modifier les octets des donnees."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError('CSV absent ou vide: ' + str(path))
    with path.open(encoding='utf-8-sig', newline='') as stream:
        first = stream.readline()
        prefaced = first.rstrip('\r\n').lower() == 'sep=;'
        if not prefaced:
            stream.seek(0)
        header = next(csv.reader(stream, delimiter=';'), None)
    if header != fields:
        raise ValueError('Le CSV existe avec un autre schema. Choisir --sortie avec un nouveau nom.')
    if prefaced:
        return None
    backup = path.with_name(path.name + '.avant_sep.bak')
    if backup.exists():
        backup = path.with_name(path.name + '.avant_sep_' + uuid.uuid4().hex[:8] + '.bak')
    # Sauvegarde avant toute conversion; aucun ecrasement d'une sauvegarde existante.
    with path.open('rb') as original, backup.open('xb') as saved:
        shutil.copyfileobj(original, saved)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='csv_excel_', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as target, path.open('rb') as original:
            if original.read(3) != b'\xef\xbb\xbf':
                original.seek(0)
            target.write(b'\xef\xbb\xbfsep=;\r\n')
            shutil.copyfileobj(original, target)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, path)
    except PermissionError as error:
        raise ValueError('Fermer le CSV dans Excel, puis relancer la commande. Original conserve.') from error
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return backup


def csv_writer(path, fields=None):
    fields = FIELDS if fields is None else fields
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists() and path.stat().st_size>0
    if exists:
        prepare_excel_csv(path, fields)
    stream = path.open('a', encoding='utf-8-sig', newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter=';')
    if not exists:
        stream.write('sep=;\r\n')
        writer.writeheader()
        stream.flush()
    return stream, writer

# --- Acquisition automatique via le Script Module Packet Tracer ---
PHASES = ('normal', 'timeout', 'restore')
CSV_FIELDS = ['campaign_id', 'phase'] + FIELDS


def parse_resources(snapshot):
    result = dict(cpu_pct=None, memory_pct=None, active_connections=None, connections_scope=None)
    codes = snapshot.get('command_statuses', {})
    cpu = snapshot.get('cpu_text', '') if codes.get('cpu_text') == 0 else ''
    found = re.search(r'CPU utilization for five seconds:\s*(\d+(?:\.\d+)?)%', cpu, re.I)
    if found:
        result['cpu_pct'] = numeric(found.group(1), 'cpu_pct', 0, 100)
    memory = snapshot.get('memory_text', '') if codes.get('memory_text') == 0 else ''
    found = re.search(r'Processor\s+Pool\s+Total:\s*(\d+)\s+Used:\s*(\d+)', memory, re.I)
    if found:
        total, used = map(int, found.groups())
        if total > 0 and 0 <= used <= total:
            result['memory_pct'] = 100 * used / total
    elif re.search(r'Head\s+Total\(b\)\s+Used\(b\)', memory, re.I):
        for line in memory.splitlines():
            tokens = line.split()
            if len(tokens) >= 4 and tokens[0].lower() == 'processor':
                try:
                    total, used = int(tokens[2]), int(tokens[3])
                except ValueError:
                    continue
                if total > 0 and 0 <= used <= total:
                    result['memory_pct'] = 100 * used / total
                break
    tcp = snapshot.get('connections_text', '') if codes.get('connections_text') == 0 else ''
    if re.search(r'Local Address', tcp, re.I) and re.search(r'Foreign Address', tcp, re.I):
        result['active_connections'] = sum(bool(re.search(r'\bESTAB(?:LISHED)?\b', line, re.I)) for line in tcp.splitlines())
        result['connections_scope'] = 'established_tcp_sessions_on_monitored_switch'
    elif re.search(r'no active TCP', tcp, re.I):
        result['active_connections'] = 0
        result['connections_scope'] = 'established_tcp_sessions_on_monitored_switch'
    return result


def load_json_file(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def module_state(folder, token):
    data = load_json_file(Path(folder) / 'module_status.json')
    if not isinstance(data, dict) or data.get('session_token') != token:
        return 'module_non_detecte'
    try:
        age = time.time() - float(data['timestamp_ms']) / 1000
    except (KeyError, ValueError, TypeError):
        return 'module_statut_invalide'
    if not 0 <= age <= 10:
        return 'module_sans_heartbeat_recent'
    state = str(data.get('state', 'inconnu'))
    detail = str(data.get('detail', ''))
    return state + (': ' + detail if detail else '')


def auto_records(folder, run_id, cfg, token):
    data = load_json_file(Path(folder) / 'interface_auto.json')
    if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('snapshots'), list):
        return [], []
    rows, evidence, seen = [], [], set()
    for snap in data['snapshots']:
        if not isinstance(snap, dict) or snap.get('run_id') != run_id or snap.get('session_token') != token:
            continue
        identity = snap.get('snapshot_id')
        if not identity or identity in seen:
            continue
        if (snap.get('device_name') != cfg['device_name'] or snap.get('device_id') != cfg['device_id']
                or snap.get('interface_id') != cfg['interface_id'] or snap.get('command_statuses', {}).get('interface_text') != 0):
            continue
        try:
            ms = numeric(snap['captured_epoch_ms'], 'capture time', 0)
            if ms is None or ms / 1000 > time.time() + 2:
                continue
            row = parse_interface(snap['interface_text'], cfg)
            row.update(run_id=run_id, timestamp=datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(),
                       snapshot_id=identity, capture_method='packet_tracer_ipc_cli')
            row.update(parse_resources(snap))
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
        seen.add(identity)
        rows.append(row)
        evidence.append(snap)
    rows.sort(key=lambda r: epoch(r['timestamp']))
    return rows, evidence


def publish_request(folder, cfg, token, active=False, run_id='', campaign_id='', phase=''):
    request = dict(version=1, session_token=token, active=bool(active), run_id=run_id,
                   campaign_id=campaign_id, phase=phase, device_name=cfg['device_name'],
                   expected_hostname=cfg['device_id'], interface_id=cfg['interface_id'])
    atomic_json(Path(folder) / 'module_session.json', request)
    return request


def wait_first_capture(folder, cfg, token, run_id):
    limit = time.perf_counter() + cfg.get('module_wait_s', 45)
    print('Attente de la premiere capture automatique du coeur...', flush=True)
    while time.perf_counter() < limit:
        records, _ = auto_records(folder, run_id, cfg, token)
        if records:
            return
        time.sleep(.2)
    detail = module_state(folder, token)
    raise ValueError('Aucune capture automatique valide. Statut: ' + detail +
                     '. Charger le module .pts, choisir le BON module_session.json et laisser le coeur au prompt SW-L3-COEUR#.')


def collect(cfg, seconds, interval, timeout, size, window_size, output, folder,
            context=None, auto_wait=True):
    """Mesure une phase. Aucun import de metrics_windows ni de collecter_3_phases."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    context = dict(context or {})
    if set(context) != {'campaign_id', 'phase'}:
        raise ValueError('campaign_id et phase requis.')
    sid, token = uuid.uuid4().hex, cfg['session_token']
    address = ('127.0.0.1', int(cfg['bridge_port']))
    history, archived = deque(maxlen=window_size), set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.bind(('127.0.0.1', int(cfg['collector_port'])))
        except OSError:
            raise ValueError('Une collecte utilise deja le port ' + str(cfg['collector_port']))
        if not check_bridge(sock, cfg, timeout):
            raise ValueError('Pont absent. Lancer 02_LAPTOP0.py dans Laptop0.')
        publish_request(folder, cfg, token, True, sid, context['campaign_id'], context['phase'])
        try:
            if auto_wait:
                wait_first_capture(folder, cfg, token, sid)
            stream, writer = csv_writer(output, CSV_FIELDS)
            with stream:
                finish_at = time.perf_counter() + seconds
                seq = 0
                while time.perf_counter() < finish_at:
                    seq += 1
                    message = dict(kind='probe', session_id=sid, seq=seq)
                    payload = json.dumps(message, separators=(',', ':')).ljust(size).encode('ascii')
                    start = time.perf_counter()
                    sent = sock.sendto(payload, address)
                    answer = wait_message(sock, address, start + timeout,
                        lambda m: m.get('kind') in ('echo', 'bridge_error') and m.get('session_id') == sid and m.get('seq') == seq)
                    end, stamp = time.perf_counter(), now()
                    status, rtt, received, echo = 'echo', None, 0, None
                    if answer and answer[0]['kind'] == 'echo':
                        echo, received = answer
                        ipaddress.IPv4Address(echo['source_ip'])
                        rtt = (end - start) * 1000
                    elif answer:
                        status = 'bridge_send_error'
                    else:
                        status = 'path_timeout' if check_bridge(sock, cfg, timeout) else 'bridge_timeout'
                    history.append(dict(start=start, end=end, rtt_ms=rtt, status=status, sent=sent, received=received))
                    row = dict.fromkeys(CSV_FIELDS, None)
                    row.update(context)
                    row.update(run_id=sid, timestamp=stamp, probe_id=seq, destination_ip=cfg['server_ip'], status=status,
                               device_id=cfg['device_id'], interface_id=cfg['interface_id'],
                               link_capacity_mbps=cfg['link_capacity_mbps'], capacity_source='nominale_declaree',
                               interface_rate_valid=0, window_ready=int(len(history) == window_size),
                               capture_method='packet_tracer_ipc_cli', module_status=module_state(folder, token))
                    row.update(probe_metrics(history))
                    if echo:
                        row['source_ip'] = echo['source_ip']
                        for name in ('active_sources', 'active_udp_flows', 'flow_window_s'):
                            row[name] = numeric(echo.get(name), name, 0)
                    records, evidence = auto_records(folder, sid, cfg, token)
                    for snap in evidence:
                        identity = snap['snapshot_id']
                        if identity not in archived:
                            with (folder / 'captures_auto.jsonl').open('a', encoding='utf-8') as proof:
                                proof.write(json.dumps(snap) + '\n')
                            archived.add(identity)
                    metrics, flags = capture_metrics(records, sid, epoch(stamp), cfg)
                    row.update(metrics)
                    if status == 'echo' and row['interface_rx_mbps'] == 0 and row['interface_tx_mbps'] == 0:
                        flags.append('compteurs_interface_a_verifier')
                        row['interface_rate_valid'] = 0
                    if not row['window_ready']:
                        flags.append('fenetre_en_initialisation')
                    if status != 'echo':
                        flags.append(status)
                    for name in ('cpu_pct', 'memory_pct', 'active_connections'):
                        if row[name] is None:
                            flags.append(name + '_non_disponible')
                    if not row['module_status'].startswith(('ready', 'capturing')):
                        flags.append('module_a_verifier')
                    row['quality_flags'] = '|'.join(flags) if flags else 'ok'
                    for name, value in list(row.items()):
                        if isinstance(value, float):
                            row[name] = round(value, 9)
                    writer.writerow(row)
                    stream.flush()
                    print(str(seq) + ': ' + status + '; RTT=' + str(row['latency_avg_ms']) +
                          ' ms; interface=' + str(row['interface_rate_valid']), flush=True)
                    pause = min(interval - (time.perf_counter() - start), finish_at - time.perf_counter())
                    if pause > 0:
                        time.sleep(pause)
        finally:
            publish_request(folder, cfg, token, False, sid, context['campaign_id'], context['phase'])
    print('CSV unique : ' + str(Path(output).resolve()))


def campaign(cfg, seconds, output, prepare=None):
    prepare = input if prepare is None else prepare
    folder, campaign_id = ROOT / 'resultats', uuid.uuid4().hex
    cfg = dict(cfg)
    cfg.setdefault('session_token', uuid.uuid4().hex)
    stream, _ = csv_writer(output, CSV_FIELDS)
    stream.close()
    publish_request(folder, cfg, cfg['session_token'])
    for phase in PHASES:
        print('\n=== ' + phase.upper() + ' ===')
        if phase == 'normal':
            print('Garder le lien Server1 actif et les programmes Server1/Laptop0 lances.')
        else:
            print('SW-ACC-SS (Switch0) > CLI :')
            action = 'shutdown' if phase == 'timeout' else 'no shutdown'
            print('enable\nconfigure terminal\ninterface FastEthernet0/2\n' + action + '\nend')
            if phase == 'restore':
                print('Attendre que le lien soit redevenu vert.')
        prepare('Enter quand cette phase est prete : ')
        collect(cfg, seconds, 1, 3, 900, 10, output, folder,
                context=dict(campaign_id=campaign_id, phase=phase))
    print('\nCampagne terminee : ' + str(Path(output).resolve()))
    print('CSV pret pour Excel. Arreter le module dans Script Engine > Stop, puis les programmes Laptop0 et Server1 > Stop.')


def main():
    parser = argparse.ArgumentParser(description='Metriques uniquement: 3 phases et captures automatiques IPC toutes les 30 s.')
    parser.add_argument('--duree', type=float, default=180, help='Secondes de mesure par phase, apres la premiere capture.')
    parser.add_argument('--sortie', type=Path, default=ROOT / 'resultats/dataset_final.csv')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--diagnostic', action='store_true', help='Verifier seulement le pont local et le statut du module.')
    modes.add_argument('--excel', action='store_true', help='Corriger les colonnes du CSV existant pour Excel, sans lancer de collecte.')
    args = parser.parse_args()
    if args.excel:
        backup = prepare_excel_csv(args.sortie, CSV_FIELDS)
        print('CSV pret pour Excel: ' + str(args.sortie.resolve()))
        if backup:
            print('Sauvegarde originale: ' + str(backup.resolve()))
        else:
            print('Separateur deja indique; aucune modification.')
        return
    if not 30 <= args.duree <= 86400:
        parser.error('duree entre 30 et 86400 secondes pour permettre deux captures au moins.')
    cfg = read_settings()
    if args.diagnostic:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1', 0))
            if not check_bridge(sock, cfg, 3):
                raise ValueError('Pont absent; lancer le programme de Laptop0.')
        request = load_json_file(ROOT / 'resultats/module_session.json') or {}
        print('Pont local OK; module: ' + module_state(ROOT / 'resultats', request.get('session_token')))
        return
    campaign(cfg, args.duree, args.sortie)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nArret. Mesures deja ecrites conservees. Verifier no shutdown sur SW-ACC-SS Fa0/2.')
    except (OSError, ValueError, KeyError, EOFError) as error:
        raise SystemExit('ERREUR: ' + str(error))
