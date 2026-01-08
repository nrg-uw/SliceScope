"""
Calculate beta(Delta) based on D(t, Delta) values.
beta(Delta) = P(delta(t) > Delta), which means that the telemetry data will be inserted into the packet.

We can calculate beta as the area under the PDF curve of sumdt_values greater than Delta.
"""
import numpy as np
import pickle
from simulator.optimizer.sumdt import generate_sumdt
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import gaussian_kde
from simulator.optimizer.helpers import measure_time
import pandas as pd
from natsort import natsorted
from simulator.optimizer.slice_paths import get_paths_for_slice

# @measure_time
def calculate_beta_metric_switch_slice(sumdt_values, Delta):
    """
    Calculate beta for a particular metric, switch, and slice based on the sumdt_values.
    Beta is calculated as the area under the PDF curve of sumdt_values greater than Delta.
    """
    sumdt_values = np.array(sumdt_values)
    beta = np.sum(sumdt_values > Delta) / len(sumdt_values)
    return beta

def calculate_beta_metric_slice(dt, slice_paths, slice_name, metric, delta, debug=False):
    """
    Calculate beta values for a metric and slice.
    """
    beta_values = {}  # switch -> beta
    paths, weights = get_paths_for_slice(slice_name, slice_paths)
    switches = {node for path in paths for node in path}
    for switch in switches:
        dt_stats = dt[switch][slice_name][metric]
        sumdt_values = generate_sumdt(dt_stats, delta)
        beta_metric_switch_slice = calculate_beta_metric_switch_slice(sumdt_values, delta)
        beta_values[switch] = beta_metric_switch_slice
    
    if debug:
        beta_df = pd.DataFrame.from_dict(beta_values, orient="index", columns=["beta"])
        beta_df.index.name = "switch"
        beta_df = beta_df.reindex(natsorted(beta_df.index))
        print(beta_df)
    
    return beta_values



def show_beta_curve(sumdt_values, Delta):
    """
    Show the beta curve for different values of Delta.
    """
    Deltas = np.linspace(0.1, 10.0, 10) * Delta
    beta_values = [calculate_beta_metric_switch_slice(sumdt_values, Delta) for Delta in Deltas]

    Deltas = Deltas * 1e6 # convert to microseconds
    plt.figure(figsize=(10, 6))
    plt.plot(Deltas, beta_values, marker='o')
    plt.xlabel("Delta (us)")
    plt.ylabel("Beta")
    plt.savefig("beta_curve.png", dpi=300)


def show_beta_area(sumdt_values, Delta):
    """Plot the PDF of sumdt_values and highlight the area under the curve for sumdt > Delta."""
    sumdt_values = np.array(sumdt_values)
    sumdt_values = sumdt_values * 1e6  # convert to microseconds
    Delta = Delta * 1e6  # convert to microseconds


    kde = gaussian_kde(sumdt_values)
    x = np.linspace(min(sumdt_values), max(sumdt_values), 1000)  # Range for evaluation
    pdf = kde(x)
    plt.figure(figsize=(10, 6))
    plt.plot(x, pdf, label="PDF")
    plt.axvline(x=Delta, color='r', linestyle='--', label=f'Delta = {Delta / 1e6} μs')
    plt.fill_between(x, pdf, where=(x >= Delta), color='red', alpha=0.5, label='Shaded Area')

    plt.xlabel("D(t, Delta) (us)")
    plt.ylabel("PDF")
    plt.savefig("beta_area.png", dpi=300)

    # calculate the area of the shaded region from the PDF
    # sanity check: the area should be equal to beta
    area = np.trapz(pdf[x >= Delta], x=x[x >= Delta])
    print(f"Area under the curve for beta i.e., D(t) > Delta: {area}")



if __name__ == "__main__":
    dt = pickle.load(open('data/dt.pkl', 'rb'))
    dt_stats = dt["s15"]["slice3"]["latency"]

    Delta = 100e-6  # in microseconds
    sumdt_values = generate_sumdt(dt_stats, Delta)

    beta = calculate_beta_metric_switch_slice(sumdt_values, Delta)
    print(f"Beta(Delta={Delta}): {beta}")

    slice_paths = pickle.load(open('data/slice_paths.pkl', 'rb'))
    Delta = 500e-6  # in microseconds
    beta_metric_slice = calculate_beta_metric_slice(dt, slice_paths, "slice3", "latency", Delta, debug=False)
    print(beta_metric_slice)

    # show_beta_area(sumdt_values, Delta)
    # show_beta_curve(sumdt_values, Delta)
    

