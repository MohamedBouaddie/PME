import csv
import json
from pathlib import Path

def build_dashboard(csv_path="dataset_final.csv", out_path="grafana_dashboard_clinique.json"):
    timestamps = []
    p = Path(csv_path)
    if p.is_file():
        with p.open("r", encoding="utf-8-sig") as f:
            first = f.readline().strip()
            delim = first[4] if first.lower().startswith("sep=") else ";"
            if not first.lower().startswith("sep="):
                f.seek(0)
            for row in csv.DictReader(f, delimiter=delim):
                ts = (row.get("timestamp") or "").strip()
                if ts:
                    timestamps.append(ts)

    time_from = min(timestamps) if timestamps else "now-15m"
    time_to = max(timestamps) if timestamps else "now"
    lbl = '{device_id=~"$device_id", phase=~"$phase"}'

    def target(expr, legend, ref="A"):
        return {
            "datasource": {"type": "prometheus", "uid": "${DS_PROMETHEUS}"},
            "expr": expr,
            "legendFormat": legend,
            "refId": ref,
        }

    def panel(pid, ptype, title, targets, unit, x, y, w, h):
        return {
            "id": pid,
            "type": ptype,
            "title": title,
            "gridPos": {"x": x, "y": y, "w": w, "h": h},
            "datasource": {"type": "prometheus", "uid": "${DS_PROMETHEUS}"},
            "targets": targets,
            "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
        }

    dashboard = {
        "__inputs": [{"name": "DS_PROMETHEUS", "label": "Prometheus", "type": "datasource", "pluginId": "prometheus"}],
        "title": "Clinique Network & Probes",
        "uid": "clinique-prometheus-auto",
        "schemaVersion": 39,
        "timezone": "utc",
        "time": {"from": time_from, "to": time_to},
        "templating": {
            "list": [
                {"name": "DS_PROMETHEUS", "type": "datasource", "query": "prometheus"},
                {"name": "device_id", "type": "query", "datasource": {"type": "prometheus", "uid": "${DS_PROMETHEUS}"}, "query": "label_values(clinique_availability_pct, device_id)", "includeAll": True, "multi": True},
                {"name": "phase", "type": "query", "datasource": {"type": "prometheus", "uid": "${DS_PROMETHEUS}"}, "query": "label_values(clinique_availability_pct, phase)", "includeAll": True, "multi": True},
            ]
        },
        "panels": [
            panel(1, "stat", "Availability (%)", [target(f"clinique_availability_pct{lbl}", "{{phase}}")], "percent", 0, 0, 6, 4),
            panel(2, "stat", "Packet Loss (%)", [target(f"clinique_packet_loss_pct{lbl}", "{{phase}}")], "percent", 6, 0, 6, 4),
            panel(3, "stat", "Avg RTT (ms)", [target(f"clinique_latency_avg_ms{lbl}", "{{phase}}")], "ms", 12, 0, 6, 4),
            panel(4, "stat", "Interface UP", [target(f"clinique_interface_up{lbl}", "{{interface_id}}")], "none", 18, 0, 6, 4),
            panel(5, "timeseries", "RTT Latency (Avg / P95 / Max)", [
                target(f"clinique_latency_avg_ms{lbl}", "Avg ({{phase}})", "A"),
                target(f"clinique_latency_p95_ms{lbl}", "P95 ({{phase}})", "B"),
                target(f"clinique_latency_max_ms{lbl}", "Max ({{phase}})", "C"),
            ], "ms", 0, 4, 12, 8),
            panel(6, "timeseries", "Interface Throughput RX / TX (Mbps)", [
                target(f"clinique_interface_rx_mbps{lbl}", "RX ({{phase}})", "A"),
                target(f"clinique_interface_tx_mbps{lbl}", "TX ({{phase}})", "B"),
            ], "Mbits", 12, 4, 12, 8),
        ],
    }

    Path(out_path).write_text(json.dumps(dashboard, indent=2), encoding="utf-8")
    print(f"Generated {out_path} ({time_from} -> {time_to})")

if __name__ == "__main__":
    build_dashboard()