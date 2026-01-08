"""
Compute the overhead (bytes/metric) for all slices based on the given beta values for a particular metric.
This is path-wise overhead averaged across all the paths for a given slice.
"""

import pickle
from simulator.optimizer.calculate_beta import calculate_beta_metric_slice
from simulator.optimizer.slice_paths import get_paths_for_slice
from natsort import natsorted
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import simulator.config as cfg

def compute_overhead_metric_slice(beta_metric_slice, slice_paths, slice_name, metric, delta):
    """
    Compute expected per-packet overhead (bytes/metric) for a metric and slice.
    """

    paths, weights = get_paths_for_slice(slice_name, slice_paths)

    def _compute_overhead_slice_path(path):
        beta_values = [beta_metric_slice[node] for node in path]
        # divide the fixed telemetry by NUM_METRICS to distribute it across all metrics
        overhead = cfg.FIXED_TELEMETRY_SIZE_BYTES / cfg.NUM_METRICS * len(path) + cfg.METRIC_SIZE_BYTES * sum(beta_values)
        return overhead
    
    overheads = [_compute_overhead_slice_path(path) for path in paths]
    weighted_overhead = sum([overhead * weight for overhead, weight in zip(overheads, weights)])
    return weighted_overhead

if __name__ == "__main__":
    results = pickle.load(open('optimizer/data/005/results.pkl', 'rb'))
    slice_slas = results["slice_slas"]
    slice_paths = results["slice_paths"]
    dt_storage = results["dt_storage"]
    dt = dt_storage[list(dt_storage.keys())[-1]]  # get the last datapoint

    beta_metric_slice = calculate_beta_metric_slice(dt, slice_paths, "slice3", "latency", 500e-6)
    overhead_metric_slice = compute_overhead_metric_slice(beta_metric_slice, slice_paths, "slice3", "latency", 500e-6)
    print(f"Overhead for slice3 with Delta={500e-6}: {overhead_metric_slice} bytes/metric")

    # max overhead is when delta=0
    beta_metric_slice = calculate_beta_metric_slice(dt, slice_paths, "slice3", "latency", 0)
    overhead_metric_slice = compute_overhead_metric_slice(beta_metric_slice, slice_paths, "slice3", "latency", 0)
    print(f"Max overhead for slice3: {overhead_metric_slice} bytes/metric")

    delta_range = np.linspace(0, 1, 20) * 0.05 * 1e-3  # 0 to 0.05 ms
    overhead_values = []
    for delta in delta_range:
        beta_metric_slice = calculate_beta_metric_slice(dt, slice_paths, "slice3", "latency", delta)
        overhead_metric_slice = compute_overhead_metric_slice(beta_metric_slice, slice_paths, "slice3", "latency", delta)
        overhead_values.append(overhead_metric_slice)

    plt.plot(delta_range * 1e3, overhead_values, marker='o')
    plt.xlabel("Delta (ms)")
    plt.ylabel("Overhead (bytes/metric)")
    plt.title("Overhead vs Delta for slice3")
    plt.grid(linestyle='--', alpha=0.6)
    plt.savefig("overhead_curve.png", dpi=300)


    



