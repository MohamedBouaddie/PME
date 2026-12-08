"""Connecte Grafana a Prometheus et installe le dashboard historique de la clinique.

Python 3.10+ avec la bibliotheque standard. Le mot de passe est demande au lancement.
GRAFANA_PASSWORD ou GRAFANA_TOKEN peuvent etre utilises dans l'environnement.
"""
import argparse
import base64
import getpass
import json
import os
from pathlib import Path
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
SOURCE_UID = "clinique126prom"
SOURCE_NAME = "Clinique - Prometheus 126"
DASHBOARD_UID = "clinique-126-historique"
EVALUATION_TIME = "1796474460"


class ApiError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Grafana:
    def __init__(self, url, authorization):
        self.url = url.rstrip("/")
        self.authorization = authorization
        # Local requests must reach the local service even when a proxy is configured.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            self.url + path, data=data, method=method,
            headers={"Authorization": self.authorization,
                     "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self.opener.open(request, timeout=60) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw)
                message = payload.get("message") or payload.get("error") or str(error)
            except ValueError:
                message = str(error)
            tips = {
                401: "Verifier le compte et le mot de passe Grafana, ou le jeton.",
                403: "Utiliser un compte administrateur de l'organisation Grafana.",
                409: "Une ressource de meme nom existe deja. Verifier son nom dans Grafana.",
                412: "La version du dashboard a change. Relancer le script pour relire sa version."
            }
            raise ApiError(error.code, f"HTTP {error.code} pour {path}: {message}. "
                           + tips.get(error.code, "")) from error
        except (urllib.error.URLError, TimeoutError, socket.timeout) as error:
            raise RuntimeError(f"Connexion a Grafana impossible a {self.url}. "
                               "Verifier que Grafana est demarre et que son port est correct.") from error

    def optional_get(self, path):
        try:
            return self.request("GET", path)
        except ApiError as error:
            if error.status == 404:
                return None
            raise


def validate_url(value):
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise argparse.ArgumentTypeError("Une URL http:// ou https:// est requise.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise argparse.ArgumentTypeError("Fournir une URL sans identifiants, requete ou fragment.")
    return value.rstrip("/")


def ensure_source(api, prometheus_url):
    path = "/api/datasources/uid/" + SOURCE_UID
    current = api.optional_get(path)
    body = {
        "uid": SOURCE_UID, "name": SOURCE_NAME, "type": "prometheus",
        "access": "proxy", "url": prometheus_url, "basicAuth": False,
        "isDefault": False,
        "jsonData": {"httpMethod": "POST", "timeInterval": "1s",
                     "prometheusType": "Prometheus", "cacheLevel": "None"}}
    if current is None:
        api.request("POST", "/api/datasources", body)
        print("Source Prometheus creee.")
    else:
        if current.get("type") != "prometheus":
            raise RuntimeError("L'UID reserve a ce pack appartient a une autre source.")
        api.request("PUT", path, body)
        print("Source Prometheus mise a jour.")
    source = api.request("GET", path)
    return source


def query(api, expression):
    params = urllib.parse.urlencode({"query": expression, "time": EVALUATION_TIME})
    result = api.request(
        "GET", "/api/datasources/proxy/uid/" + SOURCE_UID + "/api/v1/query?" + params)
    if result.get("status") != "success":
        raise RuntimeError("La requete Prometheus a echoue: " + str(result.get("error", "")))
    return result["data"]["result"]


def verify_data(api):
    count_expr = "sum(count_over_time(clinique_reponse[10m] @ 1796474460))"
    result = query(api, count_expr)
    if len(result) != 1 or float(result[0]["value"][1]) != 126:
        found = [row.get("value", [None, None])[1] for row in result]
        raise RuntimeError("Le serveur Prometheus ne retourne pas les 126 observations attendues. "
                           f"Resultat {found}. Verifier la base importee et l'URL de Prometheus.")
    phase_expr = "sum by (phase) (count_over_time(clinique_reponse[10m] @ 1796474460))"
    phases = {row["metric"]["phase"]: float(row["value"][1])
              for row in query(api, phase_expr)}
    if phases != {"normal": 42, "timeout": 42, "restore": 42}:
        raise RuntimeError("La repartition des observations differe de 42 par phase: " + str(phases))
    echo_expr = "sum by (phase) (sum_over_time(clinique_reponse[10m] @ 1796474460))"
    echoes = {row["metric"]["phase"]: float(row["value"][1])
              for row in query(api, echo_expr)}
    if echoes != {"normal": 42, "timeout": 0, "restore": 42}:
        raise RuntimeError("Les statuts des phases different de l'extrait attendu: " + str(echoes))
    warnings = []
    flags = api.request("GET", "/api/datasources/proxy/uid/" + SOURCE_UID
                        + "/api/v1/status/flags")
    lookback = flags.get("data", {}).get("query.lookback-delta")
    if lookback not in ("5s", "5.0s"):
        warnings.append("Pour limiter le prolongement des courbes, relancer Prometheus avec "
                        "--query.lookback-delta=5s. Valeur actuelle: " + str(lookback))
    print("Donnees verifiees via Grafana: 126 observations, 42 par phase.")
    return {"observations": 126, "phases": phases, "echos": echoes,
            "lookback_delta": lookback, "avertissements": warnings}


def install_dashboard(api):
    path = ROOT / "dashboard_clinique_126.json"
    dashboard = json.loads(path.read_text(encoding="utf-8-sig"))
    # Replace the import variable with the stable UID of the source installed above.
    serialized = json.dumps(dashboard).replace("${DS_PROMETHEUS_126}", SOURCE_UID)
    dashboard = json.loads(serialized)
    dashboard.pop("__inputs", None)
    dashboard.pop("__requires", None)
    current = api.optional_get("/api/dashboards/uid/" + DASHBOARD_UID)
    folder_uid = None
    if current:
        previous = current["dashboard"]
        dashboard["id"] = previous.get("id")
        dashboard["version"] = previous.get("version", 0)
        folder_uid = current.get("meta", {}).get("folderUid")
    body = {"dashboard": dashboard, "overwrite": True,
            "message": "Configuration du dashboard historique des 126 observations."}
    if folder_uid:
        body["folderUid"] = folder_uid
    receipt = api.request("POST", "/api/dashboards/db", body)
    saved = api.request("GET", "/api/dashboards/uid/" + DASHBOARD_UID)
    if len(saved["dashboard"].get("panels", [])) != 10:
        raise RuntimeError("Le dashboard enregistre ne contient pas les dix panneaux attendus.")
    return receipt, saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grafana-url", type=validate_url, default="http://localhost:3000")
    parser.add_argument("--prometheus-url", type=validate_url, default="http://localhost:9090")
    parser.add_argument("--utilisateur", default="admin")
    parser.add_argument("--sans-navigateur", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("GRAFANA_TOKEN")
    if token:
        authorization = "Bearer " + token
    else:
        password = os.environ.get("GRAFANA_PASSWORD")
        if password is None:
            password = getpass.getpass("Mot de passe Grafana pour " + args.utilisateur + " : ")
        credentials = base64.b64encode((args.utilisateur + ":" + password).encode()).decode()
        authorization = "Basic " + credentials
    api = Grafana(args.grafana_url, authorization)
    health = api.request("GET", "/api/health")
    print("Grafana detecte, version " + str(health.get("version", "inconnue")) + ".")
    source = ensure_source(api, args.prometheus_url)
    verification = verify_data(api)
    receipt, saved = install_dashboard(api)
    relative_url = receipt.get("url") or saved.get("meta", {}).get("url")
    if not relative_url:
        raise RuntimeError("Grafana a enregistre le dashboard sans retourner son URL.")
    dashboard_url = urllib.parse.urljoin(args.grafana_url + "/", relative_url)
    report = {"grafana_url": args.grafana_url, "grafana_version": health.get("version"),
              "prometheus_url": args.prometheus_url, "datasource_uid": source["uid"],
              "dashboard_uid": DASHBOARD_UID, "dashboard_url": dashboard_url,
              "verification": verification}
    (ROOT / "installation_grafana_126.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Dashboard installe, dix panneaux.")
    for warning in verification["avertissements"]:
        print("A verifier : " + warning)
    print("Ouvrir : " + dashboard_url)
    if not args.sans_navigateur:
        webbrowser.open(dashboard_url)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError) as error:
        print("ERREUR : " + str(error), file=sys.stderr)
        sys.exit(1)
