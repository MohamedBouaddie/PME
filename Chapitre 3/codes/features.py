import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin


class NetworkFeatureEngineer(BaseEstimator, TransformerMixin):
    """Ingénierie de variables réseau avec divisions sécurisées."""

    ENGINEERED_COLS = [
        "efficacite_t",
        "efficacite_t1",
        "delta_debit_echo",
        "delta_debit_offert",
        "moy_debit_echo",
        "debit_par_flux",
        "ratio_rtt",
    ]

    def fit(self, X, y=None):
        self.input_features_ = list(X.columns)
        return self

    def transform(self, X):
        df = X.copy()
        df["efficacite_t"] = np.where(
            df["debit_offert_mbps"] > 0,
            df["debit_echo_mbps"] / df["debit_offert_mbps"],
            0.0,
        )
        df["efficacite_t1"] = np.where(
            df["debit_offert_mbps_moins_1"] > 0,
            df["debit_echo_mbps_moins_1"] / df["debit_offert_mbps_moins_1"],
            0.0,
        )
        df["delta_debit_echo"] = df["debit_echo_mbps"] - df["debit_echo_mbps_moins_1"]
        df["delta_debit_offert"] = df["debit_offert_mbps"] - df["debit_offert_mbps_moins_1"]
        df["moy_debit_echo"] = df[
            ["debit_echo_mbps", "debit_echo_mbps_moins_1", "debit_echo_mbps_moins_2"]
        ].mean(axis=1)
        df["debit_par_flux"] = np.where(
            df["flux_udp"] > 0,
            df["debit_echo_mbps"] / df["flux_udp"],
            0.0,
        )
        df["ratio_rtt"] = np.where(
            df["rtt_moyen_ms"] > 0,
            df["rtt_p95_ms"] / df["rtt_moyen_ms"],
            0.0,
        )
        return df

    def get_feature_names_out(self, input_features=None):
        base = list(input_features) if input_features is not None else getattr(self, "input_features_", [])
        return np.array(base + self.ENGINEERED_COLS, dtype=object)
