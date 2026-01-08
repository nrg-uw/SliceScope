import simulator.utils.file_utils as fu
import simulator.utils.format_utils as fmt
import simulator.utils.slice_utils as su
import numpy as np
import pandas as pd


def create_timeline(telemetry_data, metric):
    timeline = {}

    # Iterate over telemetry data for each key
    for key, entry in telemetry_data.items():
        current_index = entry["current_index"]  # Get the number of valid entries

        # Select the correct metric array based on the input argument
        if metric == "latency":
            metric_data = entry["latency"]
        elif metric == "jitter":
            metric_data = entry["jitter"]
        elif metric == "loss":
            metric_data = entry["loss"]
        else:
            raise ValueError(f"Unknown metric: {metric}")

        # Only include up to the current_index to avoid unfilled entries
        timeline[key] = list(zip(entry["timestamps"][:current_index], metric_data[:current_index]))

    return timeline


def create_metric_timeline_df(telemetry_data, metric, scale=1.0):
    """
    Create a DataFrame with index as packet numbers.
    :param telemetry_data: dict with slice names as keys and dicts of telemetry data as values.
    :param metric: metric to extract from telemetry data (e.g., latency, jitter, or loss).
    :param scale: scaling factor for the metric, e.g., for latency in seconds, scale=1e-6 to convert to microseconds.
    """
    data = {}

    for slice_name, entry in telemetry_data.items():
        current_index = entry["current_index"]  # Get the number of valid entries

        # Select the appropriate metric data
        if metric == "latency":
            metric_data = entry["latency"][:current_index]
        elif metric == "jitter":
            metric_data = entry["jitter"][:current_index]
        elif metric == "loss":
            metric_data = entry["loss"][:current_index]
        else:
            raise ValueError(f"Unknown metric: {metric}")

        # Scale the metric data and create packet numbers as the index
        metric_values = np.array(metric_data) / scale
        packet_numbers = range(1, len(metric_values) + 1)

        # Add the metric values as a series to the data dictionary
        data[slice_name] = pd.Series(metric_values, index=packet_numbers)

    # Create a DataFrame from the dictionary
    df = pd.DataFrame(data)

    return df


def prepare_metric_timelines_for_tracking(experiment_dir, metric, slice_names, scale=1.0):
    """
    Prepare metric timelines for tracking. Uses per-packet timelines.
    :param experiment_dir: directory containing the experiment data.
    :param metric: metric to extract from telemetry data (e.g., latency).
    :param slice_names: list of slice names to track.
    :param scale: scaling factor for the metric, e.g., for latency in second, scale=1e-6 to convert to microseconds.

    Returns:
    - dfs: list of DataFrames containing the metric timelines for each slice.
    - labels: list of labels for each slice.
    """
    telemetry_data = fu.load_experiment_data(experiment_dir, filename="slicescope_timeline_data.pkl")
    mock_telemetry_data = fu.load_experiment_data(experiment_dir, filename="slicescope_mock_timeline_data.pkl")
    mock_timeline_stats = fu.load_experiment_data(experiment_dir, filename="slicescope_mock_timeline_stats.pkl")
    overhead_stats = fu.load_experiment_data(experiment_dir, filename="slicescope_overhead_stats.pkl")
    mock_overhead_stats = fu.load_experiment_data(experiment_dir, filename="slicescope_mock_overhead_stats.pkl")
    deltas = fu.load_experiment_data(experiment_dir, filename="slicescope_deltas.pkl")
    df = create_metric_timeline_df(telemetry_data, metric, scale)
    mock_df = create_metric_timeline_df(mock_telemetry_data, metric, scale)
    slice_slas = fu.load_experiment_data(experiment_dir, filename="slice_slas.pkl")
    error_tolerance_df = su.get_slice_error_tolerances_df(slice_slas)
    error_tolerance = error_tolerance_df[metric] / scale
    dfs = []
    labels = []
    for slice_name in slice_names:
        overhead_percent = fmt.format_percent(overhead_stats[slice_name]["percent"])
        overhead_bytes = fmt.format_bytes(overhead_stats[slice_name]["bytes"])
        slice_type = mock_timeline_stats[slice_name]["type"]
        delta = fmt.format_seconds(deltas[slice_name][metric])
        dfs.append(df[slice_name])
        labels.append(
            f"{slice_name} ({slice_type}) SSC (overhead: {overhead_percent}, {overhead_bytes}, Delta: {delta})"
        )

        overhead_percent = fmt.format_percent(mock_overhead_stats[slice_name]["percent"])
        overhead_bytes = fmt.format_bytes(mock_overhead_stats[slice_name]["bytes"])
        slice_type = mock_timeline_stats[slice_name]["type"]
        dfs.append(mock_df[slice_name])
        labels.append(f"{slice_name} ({slice_type}) INT (overhead: {overhead_percent}, {overhead_bytes})")

    return dfs, labels, error_tolerance


def process_latencies(times, latencies, aggregation_interval=None):
    timestamps = pd.to_datetime(pd.Series(times, dtype="float").apply(lambda x: pd.to_datetime(x, unit="s")))
    df = pd.DataFrame({"latency": latencies}, index=timestamps)
    df["is_zero"] = df["latency"].apply(lambda x: 1 if x == 0 else 0)

    if aggregation_interval is not None:
        resampled_df = df.resample(aggregation_interval).agg(
            {
                "latency": ["mean", "std", "median", lambda x: x.quantile(0.95)],
                "is_zero": "sum",  # Count zeros in each aggregation interval
            }
        )
        resampled_df.columns = [
            "mean_latency",
            "std_latency",
            "median_latency",
            "95th_percentile_latency",
            "zero_count",
        ]  # Rename columns
    else:
        df["mean_latency"] = df["latency"]
        df["std_latency"] = pd.NA  # Use pd.NA for missing values
        df["zero_count"] = df["is_zero"]  # Track zeros for non-aggregated data
    return df if aggregation_interval is None else resampled_df


def process_latencies_moving_average(times, latencies, window_size=100):
    """
    Process latencies to calculate moving average and moving stats.

    Args:
        times (list): List of timestamps.
        latencies (list): List of latency values.
        window_size (int): Window size for the moving average and moving stats.

    Returns:
        pd.DataFrame: DataFrame with moving average and moving stats.
    """
    # Convert times to datetime format
    timestamps = pd.to_datetime(pd.Series(times, dtype="float").apply(lambda x: pd.to_datetime(x, unit="s")))
    df = pd.DataFrame({"latency": latencies}, index=timestamps)
    df["is_zero"] = df["latency"].apply(lambda x: 1 if x == 0 else 0)

    # Calculate moving stats
    df["mean_latency"] = df["latency"].rolling(window=window_size, min_periods=1).mean()
    df["std_latency"] = df["latency"].rolling(window=window_size, min_periods=1).std()
    df["median_latency"] = df["latency"].rolling(window=window_size, min_periods=1).median()
    df["95th_percentile_latency"] = (
        df["latency"].rolling(window=window_size, min_periods=1).apply(lambda x: x.quantile(0.95), raw=False)
    )
    df["zero_count"] = df["is_zero"].rolling(window=window_size, min_periods=1).sum()

    return df


def process_latencies_v2(times, latencies, aggregation_interval=None):
    """Add overall stats to the returned DataFrame"""
    timestamps = pd.to_datetime(pd.Series(times, dtype="float").apply(lambda x: pd.to_datetime(x, unit="s")))
    df = pd.DataFrame({"latency": latencies}, index=timestamps)
    df["is_zero"] = df["latency"].apply(lambda x: 1 if x == 0 else 0)

    overall_mean = df["latency"].mean()
    overall_median = df["latency"].median()
    overall_95th_percentile = df["latency"].quantile(0.95)

    if aggregation_interval is not None:
        resampled_df = df.resample(aggregation_interval).agg(
            {
                "latency": ["mean", "std", "median", lambda x: x.quantile(0.95)],
                "is_zero": "sum",  # Count zeros in each aggregation interval
            }
        )
        resampled_df.columns = [
            "mean_latency",
            "std_latency",
            "median_latency",
            "95th_percentile_latency",
            "zero_count",
        ]  # Rename columns
    else:
        df["mean_latency"] = df["latency"]
        df["std_latency"] = pd.NA  # Use pd.NA for missing values
        df["zero_count"] = df["is_zero"]  # Track zeros for non-aggregated data

    stats_df = pd.DataFrame(
        {
            "mean_latency": [overall_mean],
            "std_latency": [pd.NA],
            "median_latency": [overall_median],
            "95th_percentile_latency": [overall_95th_percentile],
            "zero_count": [df["is_zero"].sum()],
        },
        index=["Overall"],
    )

    return (df, stats_df) if aggregation_interval is None else (resampled_df, stats_df)


def filter_by_time(df, start_time=None, stop_time=None):
    if not pd.api.types.is_datetime64_any_dtype(df.index):
        df.index = pd.to_datetime(df.index)
    df["time"] = df.index.time

    if start_time is not None:
        start_time = pd.to_datetime(start_time).time()
        df = df[df["time"] >= start_time]
    if stop_time is not None:
        stop_time = pd.to_datetime(stop_time).time()
        df = df[df["time"] <= stop_time]

    return df
