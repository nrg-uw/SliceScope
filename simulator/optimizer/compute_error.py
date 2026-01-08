"""
Compute error for a given slice based on the given beta values for a particular metric.
This is path-wise error averaged across all the paths for a given slice.
"""


import pickle
from simulator.optimizer.calculate_beta import calculate_beta_metric_slice
from simulator.optimizer.slice_paths import get_paths_for_slice, get_average_hops_for_slice
from simulator.optimizer.slice_slas import process_slice_slas
from natsort import natsorted
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

def compute_error_metric_slice(beta_metric_slice, slice_paths, slice_slas_df, slice_name, metric, delta):
    """
    Compute error for a metric and slice.
    """
    paths, weights = get_paths_for_slice(slice_name, slice_paths)

    def _compute_error_slice_path(path):
        beta_values = [beta_metric_slice[node] for node in path]
        path_length = len(path)

        # path_length - 1 because we the first switch will always have 0 error
        error = ((path_length - 1) - sum(beta_values[:-1])) * delta
        return error

    errors = [_compute_error_slice_path(path) for path in paths]
    weighted_error = sum([error * weight for error, weight in zip(errors, weights)])
    sla_value = slice_slas_df[metric][slice_name]

    # convert error to correct units for comparison with SLA
    if metric == "latency" or metric == "jitter":
        weighted_error = weighted_error * 1e3  # Convert to ms

    error_percent = (weighted_error / sla_value) * 100 if sla_value != 0 else 0
    return error_percent



if __name__ == "__main__":
    dt = pickle.load(open('data/dt.pkl', 'rb'))
    slice_paths = pickle.load(open('data/slice_paths.pkl', 'rb'))
    
    slice_slas = pickle.load(open('data/slice_slas.pkl', 'rb'))
    slice_error_tolerances = get_slice_error_tolerances(slice_slas)
    slice_slas_df = process_slice_slas(slice_slas)

    delta_range = np.linspace(0.0, 1.0, 5) * 0.05e-3
    for delta in delta_range:
        beta_slice = calculate_beta_metric_slice(dt, slice_paths, "slice3", "latency", 0.05e-3, debug=False)
        slice_error = compute_error_metric_slice(beta_slice, slice_paths, slice_slas_df, "slice3", "latency", delta)
        print(f"Delta: {delta * 1e3:.2f} ms, Error: {slice_error:.2f}%")

    # plot error for given slice for various values of Delta
    slice_name = "slice3"
    slice_type = slice_slas[slice_name]["type"]
    print(f"Plottting error of {slice_type} slice {slice_name} for various values of Delta")
    metric = "latency"

    errors = []
    for delta in delta_range:
        beta_slice = calculate_beta_metric_slice(dt, slice_paths, slice_name, metric, delta, debug=False)
        slice_error = compute_error_metric_slice(beta_slice, slice_paths, slice_slas_df, slice_name, metric, delta)
        errors.append(slice_error)
    
    plt.plot(delta_range * 1e3, errors, marker='o')
    plt.xlabel("Delta (ms)")
    plt.ylabel("Error (%)")
    plt.grid(linestyle='--', color='gray', alpha=0.5)
    plt.title(f"Error of {slice_name} ({slice_type}) for various values of Delta")
    plt.savefig("error_curve.png", dpi=300)



    