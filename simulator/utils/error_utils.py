import pandas as pd
from natsort import natsorted

import simulator.config as cfg
import simulator.utils.diff_utils as du
import simulator.utils.file_utils as fu
import simulator.utils.timeline_utils as tu
import numpy as np


def compute_error_df_for_metric(
    telemetry_data, mock_telemetry_data, metric, scale_factor=1.0
):
    timeline_df = tu.create_metric_timeline_df(
        telemetry_data, metric="latency", scale=scale_factor
    )
    mock_timeline_df = tu.create_metric_timeline_df(
        mock_telemetry_data, metric="latency", scale=scale_factor
    )
    error_stats = {}  # { slice: {}}
    for slice_name in timeline_df.columns:
        if slice_name not in error_stats:
            error_stats[slice_name] = {}

        error_timeline = np.abs(timeline_df[slice_name] - mock_timeline_df[slice_name])
        error_mean = error_timeline.mean()
        error_std = error_timeline.std()

        error_stats[slice_name]["mean"] = error_mean
        error_stats[slice_name]["std"] = error_std

    df = pd.DataFrame.from_dict(error_stats, orient="index")
    df = df.reindex(natsorted(df.index))
    return df
