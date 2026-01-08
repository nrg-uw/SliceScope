from collections import defaultdict
import simulator.telemetry.hashtable as ht
import simulator.config as cfg
from abc import ABC, abstractmethod


class SlicescopeStatsProcessor:
    def __init__(self, env, switch, w, d, distribution_strategy=None, timeout=5):
        self.env = env
        self.switch = switch
        self.hash_table = ht.HashTable(w, d)
        self.running_stats = {}  # key -> SlicescopeRunningStats
        self.diff_stats = defaultdict(dict)  # slice -> metric -> value
        self.diff_storage = defaultdict(lambda: defaultdict(list))
        # self.distribution_strategy = distribution_strategy or NormalDistributionStrategy()
        self.distribution_strategy = distribution_strategy or LaplaceDistributionStrategy()
        self.last_time = self.env.now
        self.timeout = timeout

    def lookup_bucket(self, packet, key):
        return self.hash_table.lookup_bucket(key)

    def lookup_last_metrics(self, bucket):
        if not bucket:
            return {"latency": 0, "loss": 0, "jitter": 0}
        return {
            "latency": bucket.get("latency", 0),
            "loss": bucket.get("loss", 0),
            "jitter": bucket.get("jitter", 0),
        }
    
    def check_for_reset(self):
        elapsed_time = self.env.now - self.last_time
        if elapsed_time >= self.timeout:
            self.reset_stats()
            self.last_time = self.env.now
            # print(f"Statistics at switch {self.switch} reset at {self.env.now}.")

    def update(self, packet, key, decision_metrics):
        self.check_for_reset()
        if key not in self.running_stats:
            self.running_stats[key] = SlicescopeRunningStats(key, self.distribution_strategy)

        running_stat = self.running_stats[key]
        slice_name = packet.tags.get("slice", "default_slice")

        latency_curr, _ = decision_metrics["latency_curr"]
        loss_curr, _ = decision_metrics["loss_curr"]
        jitter_curr, _ = decision_metrics["jitter_curr"]

        curr_metrics = {
            "latency": latency_curr,
            "loss": loss_curr,
            "jitter": jitter_curr,
        }

        bucket = self.lookup_bucket(packet, key)
        last_metrics = self.lookup_last_metrics(bucket)

        diff_latency = latency_curr - last_metrics["latency"]
        diff_loss = loss_curr - last_metrics["loss"]
        diff_jitter = jitter_curr - last_metrics["jitter"]

        curr_diffs = {
            "latency": diff_latency,
            "loss": diff_loss,
            "jitter": diff_jitter,
        }

        last_diff_stats = self.diff_stats[slice_name]

        # only used for debugging
        if cfg.STORE_DIFFS:
            self.diff_storage[slice_name]["latency"].append(diff_latency)
            self.diff_storage[slice_name]["loss"].append(diff_loss)
            self.diff_storage[slice_name]["jitter"].append(diff_jitter)

        new_diff_stats = running_stat.update(last_diff_stats, curr_diffs)
        self.diff_stats[slice_name] = new_diff_stats
        self.hash_table.update_buckets(key, curr_metrics)

    def reset_stats(self):
        """Resets the statistics for running_stats, diff_stats, and diff_storage."""
        self.running_stats.clear()
        self.diff_stats.clear()
        self.diff_storage.clear()
        # print(f"Statistics reset at {self.env.now}.")


class SlicescopeRunningStats:
    def __init__(self, key, distribution_strategy):
        self.key = key
        self.update_count = 0
        self.distribution_strategy = distribution_strategy
        self.stats = {}  # store running stats for each metric

    def update(self, last_diff_stats, current_diffs):
        self.update_count += 1
        new_diff_stats = {}
        metrics = ["latency", "loss", "jitter"]
        for metric in metrics:
            old_stats = last_diff_stats.get(metric, {})
            current_value = current_diffs.get(metric, 0)
            new_stats = self.distribution_strategy.update(old_stats, current_value)
            new_diff_stats[metric] = new_stats
        return new_diff_stats

    def get_parameters(self, metric):
        return self.distribution_strategy.get_parameters(self.stats.get(metric, {}))


class DistributionStrategy(ABC):
    @abstractmethod
    def update(self, last_stats, current_value):
        pass

    @abstractmethod
    def get_parameters(self):
        pass


class NormalDistributionStrategy(DistributionStrategy):
    def update(self, last_stats, current_value):
        old_count = last_stats.get("count", 0)
        old_mean = last_stats.get("mean", 0)
        old_sq_sum = last_stats.get("sq_sum", 0)

        new_count = old_count + 1
        new_mean = old_mean + (current_value - old_mean) / new_count
        new_sq_sum = old_sq_sum + (current_value - old_mean) * (current_value - new_mean)
        new_variance = new_sq_sum / new_count

        return {
            "count": new_count,
            "mean": new_mean,
            "sq_sum": new_sq_sum,
            "variance": new_variance,
        }

    def get_parameters(self, stats):
        return stats.get("mean", 0), stats.get("variance", 0)


class LaplaceDistributionStrategy(DistributionStrategy):
    def update(self, last_stats, current_value):
        old_count = last_stats.get("count", 0)
        old_mean = last_stats.get("mean", 0)
        old_sum_abs_dev = last_stats.get("sum_abs_dev", 0)

        new_count = old_count + 1
        new_mean = old_mean + (current_value - old_mean) / new_count
        new_sum_abs_dev = old_sum_abs_dev + abs(current_value - new_mean)
        new_scale = new_sum_abs_dev / new_count

        return {
            "count": new_count,
            "mean": new_mean,
            "sum_abs_dev": new_sum_abs_dev,
            "scale": new_scale,
        }

    def get_parameters(self, stats):
        return stats.get("mean", 0), stats.get("scale", 0)
