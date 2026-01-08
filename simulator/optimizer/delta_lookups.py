"""
Pre-compute lookup tables for error and overhead for different Delta values.
"""
import pickle
from simulator.optimizer.calculate_beta import calculate_beta_metric_slice
from simulator.optimizer.compute_error import compute_error_metric_slice
from simulator.optimizer.compute_overhead import compute_overhead_metric_slice
from simulator.optimizer.slice_slas import process_slice_slas
from natsort import natsorted
from simulator.optimizer.helpers import measure_time, print_function_calls
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import multiprocessing as mp


def compute_slice_lookup(dt, slice_paths, slice_slas_df, slice_name, delta, metric="latency"):
    """
    Compute error and overhead for a single slice and delta value.
    @param dt: d(t) values.
    @param slice_paths: paths for all slices.
    @param slice_slas_df: SLAs for all slices, processed as a DataFrame.
    @param slice_name: name of the slice for which error is to be computed.
    @param delta: Delta value for the given metric.
    """
    beta_metric_slice = calculate_beta_metric_slice(dt, slice_paths, slice_name, metric, delta)
    error_percent = compute_error_metric_slice(beta_metric_slice, slice_paths, slice_slas_df, slice_name, metric, delta)
    overhead = compute_overhead_metric_slice(beta_metric_slice, slice_paths, slice_name, metric, delta)
    lookup = {"slice_name": slice_name, "delta": delta, "metric": metric, "error": error_percent, "overhead": overhead}
    return lookup
    

# @measure_time
def compute_lookups_parallel(dt, slices, slice_paths, slice_slas, delta_ranges, metrics):
    """
    Compute error and overhead lookups for all Deltas and slices in parallel, for a list of metrics.
    """
    error_lookups = {} # metric -> Delta -> slice -> error (% of max error)
    overhead_lookups = {} # metric -> Delta -> slice -> overhead (bytes/metric)

    slice_slas_df = process_slice_slas(slice_slas)

    with mp.Pool(mp.cpu_count()) as pool:
        tasks = [
            pool.apply_async(compute_slice_lookup, args=(dt, slice_paths, slice_slas_df, slice_name, delta, metric))
            for metric in metrics
            for slice_name in slices
            for delta in delta_ranges[metric][slice_slas[slice_name]["type"]]
            
        ]

        for task in tasks:
            result = task.get()
            metric = result["metric"]
            delta = result["delta"]
            error = result["error"]
            overhead = result["overhead"]
            slice_name = result["slice_name"]
            error_lookups.setdefault(metric, {}).setdefault(delta, {})[slice_name] = error
            overhead_lookups.setdefault(metric, {}).setdefault(delta, {})[slice_name] = overhead
    
    return error_lookups, overhead_lookups

def lookup_to_dataframe(lookup, metric):
    """
    Convert lookup for a metric to a dataframe.
    Helps in sanity checking the lookup tables.
    """
    data = {}
    for delta, values in lookup[metric].items():
        data[delta] = values

    df = pd.DataFrame(data)
    df.index.name = "slice"
    df = df.reindex(natsorted(df.index))
    return df


if __name__ == "__main__":
    dt = pickle.load(open('data/dt.pkl', 'rb'))
    slice_paths = pickle.load(open('data/slice_paths.pkl', 'rb'))
    slice_slas = pickle.load(open('data/slice_slas.pkl', 'rb'))

    delta_ranges = {
        "URLLC": np.linspace(0.0, 1.0, 20) * 0.05 * 1e-3,
        "eMBB": np.linspace(0.0, 1.0, 20) * 1 * 1e-3,
        "mMTC": np.linspace(0.0, 1.0, 20) * 5 * 1e-3,
    }

    metrics = ["latency"]
    slices = list(slice_slas.keys())
    error_lookups, overhead_lookups = compute_lookups_parallel(dt, slices, slice_paths, slice_slas, delta_ranges, metrics)

    # Sanity check
    for metric in metrics:
        print(f"Metric: {metric}")
        print(lookup_to_dataframe(error_lookups, metric))
        print(lookup_to_dataframe(overhead_lookups, metric))
        # print()