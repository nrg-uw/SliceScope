import simulator.utils.file_utils as fu
import simulator.utils.format_utils as fmt
import pandas as pd
import simulator.config as cfg
from natsort import natsorted


def create_overhead_df(experiment_dir):
    overhead_stats = fu.load_experiment_data(
        experiment_dir, "slicescope_overhead_stats.pkl"
    )
    overhead_stats = pd.DataFrame(overhead_stats)
    return overhead_stats.T


def create_mock_overhead_df(experiment_dir):
    overhead_stats = fu.load_experiment_data(
        experiment_dir, "slicescope_mock_overhead_stats.pkl"
    )
    overhead_stats = pd.DataFrame(overhead_stats)
    return overhead_stats.T


def calculate_reduction_in_overhead(ssc_df, int_df):
    ssc_sum = ssc_df.groupby("type")["bytes"].sum()
    int_sum = int_df.groupby("type")["bytes"].sum()
    type_count = ssc_df.groupby("type")["bytes"].count()
    reduction_bytes = int_sum - ssc_sum
    reduction_percentage = (reduction_bytes / int_sum) * 100
    result_df = pd.DataFrame(
        {
            "type": ssc_sum.index,
            "overhead_ssc": ssc_sum.values,
            "overhead_int": int_sum.values,
            "reduction_bytes": reduction_bytes.values,
            "reduction_percentage": reduction_percentage.values,
            "count": type_count.values,
        }
    )

    result_df["reduction"] = result_df["reduction_bytes"].apply(fmt.format_bytes)
    return result_df


def calculate_percentage_overhead(df):
    grouped = df.groupby("type").sum()
    grouped["overhead"] = (grouped["bytes"] / grouped["total_tx_bytes_no_int"]) * 100
    result_df = grouped.reset_index()
    result_df = result_df[["type", "overhead"]]
    return result_df


def calculate_reduction_in_percentage_overhead(overhead_df, mock_overhead_df):
    """Rteturns a DataFrame with the reduction in overhead for each type"""
    ssc_percentage_df = calculate_percentage_overhead(overhead_df)
    int_percentage_df = calculate_percentage_overhead(mock_overhead_df)
    combined_df = pd.merge(
        ssc_percentage_df, int_percentage_df, on="type", suffixes=("_ssc", "_int")
    )

    combined_df["reduction"] = combined_df["overhead_int"] - combined_df["overhead_ssc"]
    return combined_df


def compute_overhead_df_for_metric(telemetry_insertions, receiver_stats_df, metric):
    """per-packet overhead (bits) across path"""
    rx_packets = receiver_stats_df["rx_packets"]
    insertions = telemetry_insertions[metric]
    insertions_mock = telemetry_insertions[f"{metric}_mock"]
    insertions_per_packet = insertions / rx_packets
    insertions_mock_per_packet = insertions_mock / rx_packets
    per_packet_overhead_fixed = (
        insertions_mock_per_packet * cfg.FIXED_TELEMETRY_SIZE_BYTES / 3
    )
    per_packet_overhead_variable = insertions_per_packet * cfg.METRIC_SIZE_BYTES
    per_packet_overhead = per_packet_overhead_fixed + per_packet_overhead_variable
    overhead_df = pd.DataFrame(
        {
            "type": receiver_stats_df["type"],
            metric: per_packet_overhead,
        }
    )
    return overhead_df


def compute_receiver_stats_df(receiver_stats):
    filtered_stats = {}  # {slice_name: {type, rx_packets, rx_bytes}}
    for receiver_name, stats in receiver_stats.items():
        slice_name = receiver_name.split("-")[0]
        if not slice_name in filtered_stats:
            filtered_stats[slice_name] = {}

        filtered_stats[slice_name] = {
            "type": stats["type"],
            "pkt_size": stats["pkt_size"],
            "rx_packets": stats["rx_packets"],
            "rx_bytes": stats["rx_bytes"],
        }

    df = pd.DataFrame.from_dict(filtered_stats, orient="index")
    df = df.reindex(natsorted(df.index))
    return df


def compute_insertions_df_for_metric(telemetry_insertions, metric):
    """Telemetry insertions for each slice. Dataframe columns are measured, intpath, reduction"""
    df = telemetry_insertions[[f"{metric}", f"{metric}_mock", "type"]].copy()
    df.rename(columns={metric: "measured", f"{metric}_mock": "intpath"}, inplace=True)
    df["reduction"] = ((df["intpath"] - df["measured"]) / df["intpath"]) * 100
    return df
