"""
The deviation delta(t, Delta) in successive measurements in the data plane depends on the threshold  Delta. Specifically, delta(t, Delta) represents the sum of deviations d(t) over all t such that sum d(t) < Delta, after which the sum resets.

Since it is impractical to learn all possible delta(t, Delta) values for various Delta, we instead focus on learning the distribution of successive deviations d(t), which is independent of Delta.

Using the learned distribution of d(t) values, we can then generate the sum of deviations D(t, Delta) in the control plane for any desired threshold Delta. This approach allows us to calculate  delta(t, Delta) efficiently for any Delta, leveraging the distribution of d(t) values.
"""


import pickle
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import gaussian_kde
from simulator.optimizer.helpers import measure_time

class LaplaceDistributionStrategy:
    """
    Generate samples from a Laplace distribution with a given mean and scale.
    Laplace distribution appears to fit the latency data quite well.
    """
    def __init__(self, mean, scale):
        self.mean = mean
        self.scale = scale

    def generate_samples(self, n_samples):
        return np.random.laplace(loc=self.mean, scale=self.scale, size=n_samples)


# @measure_time
def generate_sumdt(dt_stats, Delta, n_samples=1000):
    """
    Generate sum_dt (i.e., D(t)) values based on
    d(t) for a particular switch, slice, metric.
    The function resets the cumulative sum each time it exceeds Delta.
    dt_stats: dictionary containing mean and scale of d(t) values.
    """
    distribution_strategy = LaplaceDistributionStrategy(mean=dt_stats["mean"], scale=dt_stats["scale"])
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


if __name__ == "__main__":
    dt = pickle.load(open('data/dt.pkl', 'rb'))
    dt_stats = dt["s15"]["slice3"]["latency"]

    Delta = 0.25 * 1e-3 # 0.25 ms
    sumdt_values = generate_sumdt(dt_stats, Delta)

    # convert to ms for plotting
    sumdt_values = sumdt_values * 1e3
    Delta = Delta * 1e3 # convert to ms

    # plot the d(t) values vs t
    plt.figure(figsize=(10, 6))
    plt.plot(sumdt_values[:200]) # plot first 200 samples
    plt.axhline(y=Delta, color='r', linestyle='--')
    plt.xlabel("t")
    plt.ylabel("D(t, Delta) (ms)")
    plt.savefig("sumdt.png", dpi=300)

    # plot the pdf of sum_dt values
    kde = gaussian_kde(sumdt_values)
    x = np.linspace(min(sumdt_values), max(sumdt_values), 1000)  # Range for evaluation
    plt.figure(figsize=(10, 6))
    plt.plot(x, kde(x), label="PDF")
    plt.xlabel("D(t, Delta) (ms)")
    plt.ylabel("PDF")
    plt.savefig("sumdt_pdf.png", dpi=300)
