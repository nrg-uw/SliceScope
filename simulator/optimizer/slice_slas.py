import pickle
import seaborn as sns
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from natsort import natsorted

ERROR_TOLERANCE_FACTOR_LATENCY = 0.05  # 5%
ERROR_TOLERANCE_FACTOR_DATA_RATE = 0.05  # 5%
ERROR_TOLERANCE_FACTOR_JITTER = 0.05  # 5%
ERROR_TOLERANCE_FACTOR_LOSS = 0.05  # 5%
PROPAGATION_DELAY_TN = (
    0.75e-3  # https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=9964110
)


def process_slice_slas(slice_slas):
    """
    Process the slice SLAs into a pandas DataFrame.
    For latency, remove the propagation delay from the SLA value for easier comparison.
    Units: ms (latency, jitter), Mbps (data_rate), % (loss).
    """
    df = pd.DataFrame.from_dict(slice_slas, orient="index")
    df = df.reindex(natsorted(df.index))
    df["latency"] = (
        df["latency_ms"] - PROPAGATION_DELAY_TN
    )  # since we are only measuring sum of hop latencies
    df["data_rate"] = df["data_rate_mbps"]
    df["jitter"] = df["jitter_ms"]
    df["loss"] = df["packet_loss_percent"]
    df.drop(
        columns=["latency_ms", "data_rate_mbps", "jitter_ms", "packet_loss_percent"],
        inplace=True,
    )
    return df
