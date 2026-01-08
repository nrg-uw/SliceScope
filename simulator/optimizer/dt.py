"""Check dt.pkl and visualize the distribution of d(t) values for a particular slice and metric."""

import pickle
from sumdt import LaplaceDistributionStrategy
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd


if __name__ == "__main__":
    # dt = pickle.load(open('data/dt.pkl', 'rb'))
    slice_name = "slice3"
    # dt_datapoint = dt["s15"][slice_name]["loss"]

    dt_timeline = pickle.load(open('data/dt_timeline.pkl', 'rb'))
    
    switch_name = "s15"
    metric = "latency"

    dt_stats_timeline = []  # for a given switch -> slice -> metric
    for i, dt in dt_timeline.items():
        dt_stats_switch = dt[switch_name]
        dt_stats_slice = dt_stats_switch.get(slice_name, {}).get(metric, {})
        if dt_stats_slice:
            dt_stats_timeline.append(dt_stats_slice)

    dt_values_timeline = []
    for dt_stats in dt_stats_timeline:
        distribution_strategy = LaplaceDistributionStrategy(mean=dt_stats["mean"], scale=dt_stats["scale"])
        dt_values = distribution_strategy.generate_samples(n_samples=1000)
        dt_values_timeline.append(dt_values)

    # plot the distribution of d(t) values for each time step in separate subplots
    num_plots = len(dt_values_timeline)
    fig, axs = plt.subplots(num_plots, 1, figsize=(10, 5*num_plots))
    for i, dt_values in enumerate(dt_values_timeline):
        sns.histplot(dt_values, kde=True, ax=axs[i])
        axs[i].set_title(f"Time Step {i+1}")
        axs[i].set_xlabel("d(t) (ms)")
        axs[i].set_ylabel("Frequency")

    plt.tight_layout()
    plt.savefig("dt_distribution.png")
        
