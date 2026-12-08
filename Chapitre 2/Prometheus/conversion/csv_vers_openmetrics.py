"""Conversion des mesures CSV en historique OpenMetrics. Aucune dependance externe."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Liste volontairement limitee aux mesures qui ont fonctionne dans cette maquette.
METRIQUES = {
 'latency_avg_ms': 'RTT moyen des reponses dans la fenetre glissante, en millisecondes.',
 'latency_min_ms': 'RTT minimal des sondes, en millisecondes.',
 'latency_max_ms': 'RTT maximal des sondes, en millisecondes.',
 'latency_p95_ms': 'Percentile 95 des RTT dans la fenetre glissante, en millisecondes.',
 'rtt_variation_ms': 'Variation moyenne entre RTT successifs valides.',
 'packet_loss_pct': 'Pourcentage de pertes des sondes, hors erreurs du pont.',
 'availability_pct': 'Disponibilite du service de test, en pourcentage.',
 'probe_failure_pct': 'Pourcentage de sondes sans reponse, pont compris.',
 'bridge_failure_count': 'Nombre d erreurs du pont dans la fenetre.',
 'packets_sent': 'Sondes envoyees dans la fenetre glissante.',
 'packets_received': 'Reponses valides dans la fenetre glissante.',
 'probe_bytes_sent': 'Octets applicatifs envoyes dans la fenetre.',
 'probe_bytes_received': 'Octets applicatifs recus dans la fenetre.',
 'probe_offered_mbps': 'Debit applicatif offert par les sondes, en Mbps.',
 'probe_received_mbps': 'Debit applicatif recu des sondes, en Mbps.',
 'active_sources': 'Sources IP actives du service de test uniquement.',
 'active_udp_flows': 'Flux UDP actifs du service de test uniquement.',
 'active_connections': 'Sessions TCP etablies du switch lui-meme.',
 'cpu_pct': 'CPU affiche par le switch simule, en pourcentage.',
 'interface_up': 'Etat du port surveille: 1 actif, 0 inactif.',
 'link_capacity_mbps': 'Capacite du lien, pas son debit mesure, en Mbps.',
 'interface_rate_valid': 'Validite des taux d interface: 1 valides, 0 a verifier.',
 'window_ready': 'Fenetre de dix sondes complete: 1 oui, 0 non.',
}
LABELS = ('campaign_id','phase','run_id','device_id','interface_id','destination_ip')

def convertir(source, sortie):
 source, sortie = Path(source), Path(sortie)
 if source.resolve() == sortie.resolve():
  raise ValueError('Le fichier de sortie doit etre different du CSV source.')
 series = defaultdict(dict)
 phases = Counter()
 dates = []
 with source.open(encoding='utf-8-sig', newline='') as f:
  first = f.readline()
  sep = first.strip()[4:] if first.strip().lower().startswith('sep=') else None
  if sep is None:
   sep = ';' if first.count(';') > first.count(',') else ','
   f.seek(0)
  if sep not in (';', ',','\t'):
   raise ValueError('Separateur CSV non pris en charge.')
  reader = csv.DictReader(f, delimiter=sep)
  if not {'timestamp','phase','run_id'}.issubset(reader.fieldnames or []):
   raise ValueError('Colonnes timestamp, phase et run_id requises.')
  for numero, row in enumerate(reader, 2):
   if None in row or any(v is None for v in row.values()):
    raise ValueError(f'Ligne CSV incomplete: {numero}. Fermer la collecte avant conversion.')
   date = datetime.fromisoformat(row['timestamp'].replace('Z','+00:00'))
   if date.tzinfo is None:
    raise ValueError(f'Fuseau horaire absent, ligne {numero}.')
   millis = int(round(date.timestamp()*1000))
   dates.append(millis); phases[row['phase']] += 1
   labels = ','.join(k+'='+json.dumps(row.get(k,''),ensure_ascii=True) for k in LABELS)
   values = {k: row.get(k,'') for k in METRIQUES}
   values['reponse'] = '1' if row.get('status') == 'echo' else '0'
   for name, value in values.items():
    if value == '':
     continue
    number = float(value)
    if not math.isfinite(number):
     raise ValueError(f'Valeur non finie: {name}, ligne {numero}.')
    key = ('clinique_'+name, labels)
    if millis in series[key]:
     raise ValueError('Horodatage duplique pour la meme serie.')
    series[key][millis] = number
 if not dates:
  raise ValueError('Le CSV ne contient aucune mesure.')
 descriptions = {'clinique_'+k:v for k,v in METRIQUES.items()}
 descriptions['clinique_reponse'] = 'Resultat de la sonde: 1 reponse valide, 0 sans reponse.'
 lines = []
 for name in sorted({k[0] for k in series}):
  lines.extend(['# HELP '+name+' '+descriptions[name], '# TYPE '+name+' gauge'])
  for key in sorted(k for k in series if k[0] == name):
   for ms, value in sorted(series[key].items()):
    # OpenMetrics utilise des secondes; la TSDB stocke des millisecondes.
    lines.append(f'{name}{{{key[1]}}} {value:.17g} {ms//1000}.{ms%1000:03d}')
 lines.append('# EOF')
 sortie.parent.mkdir(parents=True,exist_ok=True)
 sortie.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 stats = dict(lignes=len(dates), phases=dict(phases), debut_ms=min(dates),fin_ms=max(dates),
              series=len(series), echantillons=sum(map(len,series.values())),
              sha256_csv=hashlib.sha256(source.read_bytes()).hexdigest())
 sortie.with_suffix('.json').write_text(json.dumps(stats,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
 return stats

if __name__ == '__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--csv',type=Path,default=ROOT/'dataset_final_126.csv')
 p.add_argument('--sortie',type=Path,default=ROOT/'clinique_126.openmetrics')
 a=p.parse_args()
 try:
  print(json.dumps(convertir(a.csv,a.sortie),indent=2,ensure_ascii=False))
 except (OSError,ValueError) as e:
  raise SystemExit('ERREUR: '+str(e))
