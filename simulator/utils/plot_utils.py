import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import os
import simulator.utils.timeline_utils as tu


def configure_matplotlib():
    plt.rcParams.update(
        {
            "axes.labelsize": 10,
            "font.size": 10,
            "legend.fontsize": 10,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "text.usetex": True,
            "font.family": "serif",
            "figure.figsize": [4.5, 4.5],
            "legend.fancybox": False,
            "legend.frameon": True,
            "legend.edgecolor": "black",
        }
    )


def clear_plots(plot_dir="plots"):
    """
    Clear the plot directory before a new run.
    """
    import os
    import shutil

    if os.path.exists(plot_dir):
        shutil.rmtree(plot_dir)
    os.makedirs(plot_dir)


def plot_network_load(load_timeline, window_size=100, file_name="network_load.pdf", plot_dir="plots"):
    """
    Plot the network load over time using Matplotlib,
    including smoothed mean and variance with a rolling window.

    Args:
        load_timeline (dict): A dictionary with timestamps and network load in bps.
        window_size (int): The size of the rolling window for smoothing.
    """
    # Convert to DataFrame for easier handling
    df = pd.DataFrame(list(load_timeline.items()), columns=["time", "load"])
    df.set_index("time", inplace=True)

    # Convert load from bps to Mbps
    df["load"] = df["load"] / 1e6

    # Compute rolling mean and variance
    df["rolling_mean"] = df["load"].rolling(window=window_size, min_periods=1).mean()
    df["rolling_var"] = df["load"].rolling(window=window_size, min_periods=1).var()

    times = df.index
    rolling_mean = df["rolling_mean"]
    rolling_var = df["rolling_var"]

    plt.figure(figsize=(12, 8))

    # Plot rolling mean
    plt.plot(times, rolling_mean, color="b", linestyle="-", label=f"Rolling Mean (window={window_size})")

    # Plot rolling variance as shaded area
    lower_bound = rolling_mean - np.sqrt(rolling_var)
    upper_bound = rolling_mean + np.sqrt(rolling_var)

    # Ensure the fill between does not go below zero
    lower_bound = lower_bound.clip(lower=0)

    plt.fill_between(times, lower_bound, upper_bound, color="b", alpha=0.2, label="Rolling Variance")

    plt.title("Network Load Over Time")
    plt.xlabel("Time (s)")
    plt.ylabel("Network Load (Mbps)")
    plt.legend()
    plt.grid(True)
    plt.savefig(os.path.join(plot_dir, file_name), format="pdf", dpi=300)
    plt.close()


def plot_active_flows(load_timeline, window_size=100, file_name="active_flows.pdf", plot_dir="plots"):
    """
    Plot the network load over time using Matplotlib.

    Args:
        load_timeline (dict): A dictionary with timestamps and active flow counts.
    """
    # Convert to DataFrame for easier handling
    df = pd.DataFrame(list(load_timeline.items()), columns=["time", "active_flows"])
    df.set_index("time", inplace=True)

    times = df.index
    active_flows = df["active_flows"]

    plt.figure(figsize=(12, 8))

    plt.plot(times, active_flows, color="b", linestyle="-", label="Active Flows")

    plt.title("Active Flows Over Time")
    plt.xlabel("Time (s)")
    plt.ylabel("Active Flows")
    plt.legend()
    plt.grid(True)
    plt.savefig(os.path.join(plot_dir, file_name), format="pdf", dpi=300)
    plt.close()


def plot_per_packet_hop_latencies(
    hop_latency_timeline, filter_ports=None, window_size=100, filename="hop_latency", plot_dir="plots"
):
    """
    Plot the hop latencies of switches in the network over time using Matplotlib,
    including smoothed mean and variance with a rolling window.

    Args:
        hop_latency_timeline (dict): A dictionary with timestamps and hop latencies.
        filter_ports (list): A list of ports to filter the hop latencies.
        window_size (int): The size of the rolling window for smoothing.
    """
    for port_name, hop_latencies in hop_latency_timeline.items():
        if filter_ports and port_name not in filter_ports:
            continue

        # Convert to DataFrame for easier handling
        df = pd.DataFrame(list(hop_latencies.items()), columns=["time", "latency"])
        df.set_index("time", inplace=True)

        df["latency"] = df["latency"] * 1e6  # convert to microseconds

        # Compute rolling mean and variance
        df["rolling_mean"] = df["latency"].rolling(window=window_size, min_periods=1).mean()
        df["rolling_var"] = df["latency"].rolling(window=window_size, min_periods=1).var()

        times = df.index
        rolling_mean = df["rolling_mean"]
        rolling_var = df["rolling_var"]

        plt.figure(figsize=(12, 8))

        # Plot rolling mean
        plt.plot(times, rolling_mean, color="r", linestyle="-", label=f"Rolling Mean (window={window_size})")

        # Plot rolling variance as shaded area
        lower_bound = rolling_mean - np.sqrt(rolling_var)
        upper_bound = rolling_mean + np.sqrt(rolling_var)

        # Ensure the fill between does not go below zero
        lower_bound = lower_bound.clip(lower=0)

        plt.fill_between(times, lower_bound, upper_bound, color="r", alpha=0.2, label="Rolling Variance")

        plt.title(f"Hop Latency Over Time for {port_name}")
        plt.xlabel("Time (s)")
        plt.ylabel("Hop Latency (us)")
        plt.legend()
        plt.grid(True)
        plt.savefig(os.path.join(plot_dir, f"{filename}_{port_name}.pdf"), format="pdf", dpi=300)
        plt.close()


def plot_load_vs_hop_latency(load_timeline, hop_latency_timeline, filter_ports=None, plot_dir="plots"):
    """
    Plot the network load vs hop latencies using a scatter plot.
    Note: hop latencies should be at the same time points as the network load.
    Args:
        load_timeline (dict): the network load timeline
        hop_latency_timeline (dict): the hop latency timeline
        filter_ports (list): a list of ports to filter the hop lat.
    """
    if filter_ports is None:
        filter_ports = hop_latency_timeline.keys()

    for port_name in filter_ports:
        if port_name not in hop_latency_timeline:
            continue

        load_times = sorted(load_timeline.keys())
        load_values = [load_timeline[time] for time in load_times]
        load_values = np.array(load_values) / 1e6  # convert to Mbps
        hop_times = sorted(hop_latency_timeline[port_name].keys())
        hop_values = [hop_latency_timeline[port_name][time] for time in hop_times]
        hop_values = np.array(hop_values) * 1e6  # convert to microseconds

        if load_times != hop_times:
            hop_values = np.interp(load_times, hop_times, hop_values)

        plt.figure(figsize=(10, 6))
        plt.scatter(load_values, hop_values, marker=".", color="b")
        plt.title(f"Load vs Hop Latency for {port_name}")
        plt.xlabel("Network Load (Mbps)")
        plt.ylabel("Hop Latency (us)")
        plt.grid(True)
        plt.savefig(os.path.join(plot_dir, f"load_vs_hop_latency_{port_name}.pdf"), format="pdf", dpi=300)
        plt.close()


def plot_metric_timeline(df, slice_names, slice_types, ylabel, num_points, window=5):
    """Plot metric timeline with index as packets."""
    fig = plt.figure(figsize=(16, 3))
    for i, slice_name in enumerate(slice_names):
        slice_type = slice_types[i]
        series = df[slice_name].iloc[:num_points]
        times = df.index[:num_points]
        moving_average = series.rolling(window=window).mean()
        plt.plot(times, moving_average, label=f"{slice_name} ({slice_type})", marker="", linestyle="-")
    plt.xlabel("Num packets")
    plt.ylabel(ylabel)
    plt.grid()
    plt.legend()


def plot_latency_timeline_tracking(dfs, labels, error_tolerances, ylabel, num_points=1000, window=5):
    """Plot latency timeline tracking for each slice."""
    num_slices = len(dfs) // 2
    fig, axs = plt.subplots(num_slices, 1, figsize=(16, 3 * num_slices), sharex=True)

    for i in range(num_slices):
        scs_df = dfs[2 * i].iloc[:num_points]
        int_df = dfs[2 * i + 1].iloc[:num_points]

        scs_times = scs_df.index
        int_times = int_df.index

        scs_moving_avg = scs_df.rolling(window=window).mean()
        int_moving_avg = int_df.rolling(window=window).mean()

        ax = axs[i]
        ax.plot(scs_times, scs_moving_avg, label=labels[2 * i], marker="", linestyle="-")
        ax.plot(int_times, int_moving_avg, label=labels[2 * i + 1], marker="", linestyle="-")

        slice_name = f"slice{i + 1}"
        tolerance = error_tolerances[slice_name]
        ax.fill_between(int_times, int_moving_avg - tolerance, int_moving_avg + tolerance, color="skyblue", alpha=0.3)

        ax.set_ylabel(ylabel)
        ax.grid()
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.25), ncol=1)

    axs[-1].set_xlabel("Num packets")
    plt.tight_layout()
    plt.show()
