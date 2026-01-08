import pandas as pd
from natsort import natsorted
import matplotlib.pyplot as plt
import numpy as np
from numba import njit


def switch_diff_timeline_to_df(diff_timelines, switch_name):
    """
    Convert a switch diff timeline to a DataFrame.
    :param diff_timeline: the diff timelines for all switches
    """
    switch_diff_timeline = diff_timelines[switch_name]
    df = pd.DataFrame.from_dict(switch_diff_timeline, orient="index")
    df = df.reindex(natsorted(df.index))
    return df


def plot_diff_timeline_histogram(diff_values, scale_factor=1.0):
    """
    Plot a histogram of the differences.
    """
    fig = plt.figure(figsize=(10, 6))
    diff_values = np.array(diff_values) / scale_factor
    plt.hist(diff_values, bins=50)
    plt.xlabel("d(t)")
    plt.ylabel("Frequency")
    plt.grid()


def plot_diff_timeline(diff_values, scale_factor=1.0, start=0, num_points=None):
    """
    Plot the timeline of diff values.
    """
    diff_values = np.array(diff_values) / scale_factor
    end = start + num_points if num_points is not None else len(diff_values)
    fig = plt.figure(figsize=(16, 4))
    plt.plot(diff_values[start:end])
    plt.xlabel("t")
    plt.ylabel("d(t)")
    plt.grid()
    plt.show()


def plot_diff_timelines(
    diff_timelines,
    slice_type_dict,
    switch,
    metric,
    scale_factor=1.0,
    start=0,
    num_points=None,
):
    diff_df = switch_diff_timeline_to_df(diff_timelines, switch)
    slices = diff_df.index
    n_slices = len(slices)
    n_cols = 3
    n_rows = (n_slices + n_cols - 1) // n_cols

    fig, axes = plt.subplots(nrows=n_rows, ncols=n_cols, figsize=(16, 3 * n_rows))
    axes = axes.flatten()

    if (
        n_slices == 1
    ):  # Handle case where there's only one slice (axes will not be an array)
        axes = [axes]
    for i, slice_name in enumerate(slices):
        diff_values = np.array(diff_df[metric][slice_name]) / scale_factor
        end = start + num_points if num_points is not None else len(diff_values)
        slice_type = slice_type_dict[slice_name]["type"]

        ax = axes[i]
        ax.plot(diff_values[start:end], label=f"{slice_name}({slice_type})")
        ax.set_xlabel("t")
        ax.set_ylabel(f"d(t)")
        ax.grid()
        ax.legend()

    plt.tight_layout()
    plt.show()


def plot_sum_dt_timeline(
    deviation_values, Delta, scale_factor=1.0, start=0, num_points=None
):
    """
    Plot the timeline of devaition values.
    """
    fig, ax = plt.subplots(figsize=(16, 3))
    deviation_values = np.array(deviation_values) / scale_factor
    end = start + num_points if num_points is not None else len(deviation_values)
    ax.plot(deviation_values[start:end], marker="x", label="D(t)")
    Delta = Delta / scale_factor
    ax.axhline(y=Delta, color="r", linestyle="--", label=f"Delta = {Delta:.2f}")
    ax.set_xlabel("t")
    ax.set_ylabel("D(t)")
    ax.grid()
    ax.legend()


def plot_sum_dt(deviation_values, Delta, scale_factor=1.0, start=0, num_points=None):
    """
    Plot the timeline of deviation values and its CDF.
    """
    deviation_values = np.array(deviation_values) / scale_factor
    Delta = Delta / scale_factor
    end = start + num_points if num_points is not None else len(deviation_values)

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(20, 3), gridspec_kw={"width_ratios": [2, 1]}
    )

    # Plot the deviation values
    ax1.plot(deviation_values[start:end], label="D(t)")
    ax1.axhline(y=Delta, color="r", linestyle="--", label=f"Delta = {Delta:.2f}")
    ax1.set_xlabel("t")
    ax1.set_ylabel("D(t)")
    ax1.grid(True)
    ax1.legend()

    # Plot the CDF
    sorted_values = np.sort(deviation_values)
    cdf = np.arange(1, len(sorted_values) + 1) / len(sorted_values)

    ax2.plot(sorted_values, cdf, label="CDF of D(t)")

    # Draw vertical line at Delta
    ax2.axvline(x=Delta, color="r", linestyle="--", label=f"Delta = {Delta:.2f}")

    # Shade the area where CDF > Delta
    if Delta <= sorted_values[-1]:
        shade_index = np.searchsorted(sorted_values, Delta, side="right")
        beta = 1 - cdf[shade_index - 1]  # Area under CDF from Delta to end
        ax2.fill_between(
            sorted_values[shade_index:],
            0,
            cdf[shade_index:],
            color="skyblue",
            alpha=0.5,
            label=f"beta(Delta) = {beta:.2f}",
        )

    ax2.set_xlabel("D(t)")
    ax2.set_ylabel("CDF")
    ax2.grid(True)
    ax2.legend()

    plt.tight_layout()
    plt.show()


def plot_diff_timeline_histograms_for_slice(
    diff_timelines, slice_name, metric, switches, scale_factor=1.0
):
    n_switches = len(switches)
    n_cols = 3
    n_rows = (n_switches + n_cols - 1) // n_cols

    fig, axes = plt.subplots(nrows=n_rows, ncols=n_cols, figsize=(16, 3 * n_rows))
    axes = axes.flatten()

    valid_plots = 0
    for i, switch in enumerate(switches):
        diff_df = switch_diff_timeline_to_df(diff_timelines, switch)
        diff_values = (
            np.array(diff_df[metric][slice_name]) / scale_factor
            if slice_name in diff_df.index
            else []
        )
        if len(diff_values) > 0:
            ax = axes[valid_plots]
            ax.hist(diff_values, bins=100, label=switch)
            ax.set_xlabel("d(t)")
            ax.set_ylabel("Frequency")
            ax.legend()
            valid_plots += 1  # Move to the next subplot only if data was plotted

    # Hide any unused subplots
    for i in range(valid_plots, len(axes)):
        fig.delaxes(axes[i])

    plt.tight_layout()
    plt.show()


class NormalDistributionStrategy:
    def __init__(self, mean, variance):
        self.mean = mean
        self.variance = variance

    def generate_samples(self, n_samples):
        return np.random.normal(
            loc=self.mean, scale=np.sqrt(self.variance), size=n_samples
        )


class LaplaceDistributionStrategy:
    def __init__(self, mean, scale):
        self.mean = mean
        self.scale = scale

    def generate_samples(self, n_samples):
        return np.random.laplace(loc=self.mean, scale=self.scale, size=n_samples)


def generate_sum_dt_from_dt(dt_stats, Delta, n_samples=1000):
    """
    Generate sum_dt (i.e., D(t)) values based on
    diff_stats for a particular switch, slice, metric.
    The function resets the cumulative sum each time it exceeds Delta.
    """
    distribution_strategy = LaplaceDistributionStrategy(
        mean=dt_stats["mean"], scale=dt_stats["scale"]
    )
    dt_values = distribution_strategy.generate_samples(n_samples)
    sumdt_values = np.zeros(n_samples)  # pre-allocate numpy array for efficiency
    current_sum = 0.0

    for i in range(n_samples):
        current_sum += dt_values[i]
        sumdt = np.abs(current_sum)
        if sumdt >= Delta:
            current_sum = 0.0
        sumdt_values[i] = sumdt
    return sumdt_values


def generate_sum_dt_from_oracle_dt(diff_values, Delta):
    """
    generate D(t) from d(t) distribution that is fully known (i.e., oracle d(t))
    """
    sumdt_values = np.zeros(range(diff_values))
    current_sum = 0.0

    for i, value in enumerate(diff_values):
        current_sum += value
        sumdt = np.abs(current_sum)
        if sumdt >= Delta:
            current_sum = 0.0
        sumdt_values[i] = sumdt

    return sumdt_values


def calculate_beta_from_sum_dt(sum_dt_values, Delta, scale_factor=1.0):
    """
    Calculate beta from sum_dt values.
    """
    sum_dt_values = np.array(sum_dt_values) / scale_factor
    Delta = Delta / scale_factor

    sorted_values = np.sort(sum_dt_values)
    cdf = np.arange(1, len(sorted_values) + 1) / len(sorted_values)

    # Find the index where values start being greater than Delta
    shade_index = np.searchsorted(sorted_values, Delta, side="right")

    # Calculate beta as the area under CDF where CDF > Delta
    beta = 1 - cdf[shade_index - 1] if shade_index > 0 else 1
    return beta


def calculate_beta_for_switch_and_metric(
    diff_stats, switch, Delta, metric, scale_factor=1.0
):
    switch_diff_stats = diff_stats[switch]
    beta_values = {}
    for slice_name, metrics in switch_diff_stats.items():
        if metric in metrics:
            dt = metrics[metric]
            sum_dt_values = generate_sum_dt_from_dt(dt, Delta=Delta, n_samples=1000)
            beta = calculate_beta_from_sum_dt(
                sum_dt_values, Delta, scale_factor=scale_factor
            )
        beta_values[slice_name] = beta

    beta_df = pd.DataFrame.from_dict(beta_values, orient="index", columns=["beta"])
    beta_df.index.name = "slice"
    beta_df = beta_df.reindex(natsorted(beta_df.index))
    return beta_df


def calculate_beta_for_metric(diff_stats, Delta, metric, scale_factor=1.0):
    all_beta_values = {}  # {slice: {switch: beta}}
    switch_names = list(diff_stats.keys())

    for switch in switch_names:
        switch_beta_df = calculate_beta_for_switch_and_metric(
            diff_stats, switch, Delta, metric, scale_factor
        )
        for slice_name, beta in switch_beta_df["beta"].items():
            if slice_name not in all_beta_values:
                all_beta_values[slice_name] = {}
            all_beta_values[slice_name][f"{switch}"] = beta

    beta_df = pd.DataFrame.from_dict(all_beta_values, orient="index")
    beta_df.index.name = "slice"
    beta_df = beta_df.reindex(natsorted(beta_df.index))
    beta_df = beta_df.reindex(natsorted(beta_df.columns), axis=1)
    beta_df = beta_df.fillna(0.0)  # Fill NaN values with 0.0
    return beta_df


def diff_stats_to_df(
    diff_stats, switch, slice_type_dict, metric="latency", scale_factor=1.0
):
    data = {"slice": [], "diff_mean": [], "diff_stdev": [], "type": []}
    diff_stats_switch = diff_stats[switch]
    for slice_name, metrics in diff_stats_switch.items():
        slice_type = slice_type_dict[slice_name]["type"]
        if metric in metrics:
            data["slice"].append(slice_name)
            data["diff_mean"].append(metrics[metric]["mean"] / scale_factor)
            data["diff_stdev"].append(
                np.sqrt(metrics[metric]["variance"]) / scale_factor
            )
            data["type"].append(slice_type)
    df = pd.DataFrame(data)
    df.set_index("slice", inplace=True)
    df = df.reindex(natsorted(df.index))
    return df
