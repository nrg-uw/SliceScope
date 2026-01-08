"""
A slice can have flows from multiple applications running on it.
These applications have similar requirements.
A slice SLA is guaranteed on average for all flows.
There is no per-flow SLA guarantee.
For applications requiring per-flow guarantees, a dedicated slice should be created.
"""

import random
import math
from .format_utils import format_rate, format_bytes
from tabulate import tabulate
import simulator.config as cfg
from simulator.config import SCALE_FACTOR
import simulator.utils.file_utils as fu
import pandas as pd
from natsort import natsorted

random.seed(cfg.RANDOM_SEED)


# FIXME
def get_slice_sla(slice_type: str):
    """
    Returns the SLA range for the given slice type.
    Args:
        slice_type (str): Type of 5G slice ('eMBB', 'URLLC', 'mMTC', 'eMBB-LLC')
    Returns:
        dict[str, float]: SLA dict with KPI values (data rate, latency, packet loss, jitter) for the slice.
    """

    if slice_type == "eMBB":
        data_rate_mbps = random.uniform(15, 50)
        latency_ms = random.uniform(10, 50)  # ms
        packet_loss_percent = random.uniform(0.1, 1)  # %
        jitter_ms = random.uniform(5, 30)  # ms

    elif slice_type == "URLLC":
        data_rate_mbps = random.uniform(1, 10)
        latency_ms = random.uniform(1, 5)
        packet_loss_percent = random.uniform(0.0, 0.001)
        jitter_ms = random.uniform(0, 1)

    elif slice_type == "mMTC":
        data_rate_mbps = random.uniform(0.001, 0.1)
        latency_ms = random.uniform(50, 100)
        packet_loss_percent = random.uniform(1, 10)
        jitter_ms = random.uniform(50, 100)

    elif slice_type == "eMBB-LLC":
        data_rate_mbps = random.uniform(50, 1000)
        latency_ms = random.uniform(5, 10)
        packet_loss_percent = random.uniform(0.0, 0.1)
        jitter_ms = random.uniform(1, 10)

    else:
        raise ValueError(f"Invalid slice type: {slice_type}")

    return {
        "type": slice_type,
        "data_rate_mbps": data_rate_mbps,
        "latency_ms": latency_ms,
        "packet_loss_percent": packet_loss_percent,
        "jitter_ms": jitter_ms,
    }


# ---------------------------------------
# NEW MODEL
# ---------------------------------------
# Per-slice-type configuration based on realistic 5G profiles
SLICE_TYPE_CONFIG = {
    "eMBB": {
        "users_range": (15, 35),
        "rate_mbps_per_user": (15, 50),
        "pkt_size_bytes": (1000, 1400),
    },
    "URLLC": {
        "users_range": (3, 10),
        "rate_mbps_per_user": (1, 10),
        "pkt_size_bytes": (20, 250),
    },
    "mMTC": {
        "pps_range": (3000, 7000),  # direct control over pps, not Mbps × users
        "pkt_size_bytes": (20, 125),
    },
}


def generate_slice_profile(env, slice_id, slice_type):
    cfg = SLICE_TYPE_CONFIG[slice_type]
    rng = random.Random(slice_id + 42)  # Deterministic per slice

    if slice_type == "mMTC":
        pps = rng.uniform(*cfg["pps_range"]) * SCALE_FACTOR
        pkt_size = rng.randint(*cfg["pkt_size_bytes"]) * SCALE_FACTOR
        num_users = 10000  # Informative only
        per_user_rate = 0  # Not meaningful

        def interval_dist():
            return rng.expovariate(pps)

        def burst_size_dist():
            return rng.randint(50, 500)

        def burst_interval_dist():
            return rng.expovariate(1 / 10)  # Mean 10s between bursts

    else:
        num_users = rng.randint(*cfg["users_range"])
        per_user_rate = rng.uniform(*cfg["rate_mbps_per_user"]) * SCALE_FACTOR
        pkt_size = rng.randint(*cfg["pkt_size_bytes"])

        agg_rate_mbps = num_users * per_user_rate
        agg_rate_bps = agg_rate_mbps * 1e6
        pps = agg_rate_bps / (pkt_size * 8)

        def interval_dist():
            t = env.now
            modulation = 1 + 0.3 * math.sin(2 * math.pi * (t % 60) / 60)
            return rng.expovariate(pps * modulation)

        if slice_type == "eMBB":

            def burst_size_dist():
                return max(1, int(rng.gauss(100, 20)))  # Avg burst = 100 packets

            def burst_interval_dist():
                return rng.expovariate(1 / 0.1)  # Mean = 100ms between bursts

        elif slice_type == "URLLC":

            def burst_size_dist():
                return 5  # Short bursts for low-latency

            def burst_interval_dist():
                return rng.expovariate(1 / 0.001)  # Mean = 1ms between bursts

    def pkt_size_dist():
        return max(64, int(rng.gauss(pkt_size, 10)))

    return {
        "slice_id": slice_id,
        "slice_type": slice_type,
        "num_users": num_users,
        "per_user_rate_mbps": per_user_rate,
        "pkt_size": pkt_size,
        "pps": pps,
        "agg_rate_mbps": pps * pkt_size * 8 / 1e6,
        "interval_dist": interval_dist,
        "pkt_size_dist": pkt_size_dist,
        "burst_size_dist": burst_size_dist,
        "burst_interval_dist": burst_interval_dist,
    }


def get_slice_slas_df(slice_slas):
    df = pd.DataFrame.from_dict(slice_slas, orient="index")
    df = df.reindex(natsorted(df.index))
    return df


def get_slice_error_tolerances_df(slice_slas):
    sla_df = get_slice_slas_df(slice_slas)
    sla_df = sla_df.drop(columns=["data_rate_mbps"])

    # convert to default scale
    sla_df["latency"] = sla_df["latency_ms"] / 1000  # convert to seconds
    sla_df["jitter"] = sla_df["jitter_ms"] / 1000  # convert to seconds
    sla_df["loss"] = sla_df["packet_loss_percent"] / 100  # convert to ratio (0, 1)

    # create error tolerance df
    error_tolerance_df = sla_df[["type", "latency", "loss", "jitter"]].copy()
    error_tolerance_df["latency"] = (
        error_tolerance_df["latency"] * cfg.ERROR_TOLERANCE_FACTOR_PER_METRIC["latency"]
    )
    error_tolerance_df["loss"] = (
        error_tolerance_df["loss"] * cfg.ERROR_TOLERANCE_FACTOR_PER_METRIC["loss"]
    )
    error_tolerance_df["jitter"] = (
        error_tolerance_df["jitter"] * cfg.ERROR_TOLERANCE_FACTOR_PER_METRIC["jitter"]
    )

    # add columns for debug
    error_tolerance_df["latency_us"] = error_tolerance_df["latency"] / 1e-6
    error_tolerance_df["loss_%"] = error_tolerance_df["loss"] * 100
    error_tolerance_df["jitter_us"] = error_tolerance_df["jitter"] / 1e-6
    return error_tolerance_df
