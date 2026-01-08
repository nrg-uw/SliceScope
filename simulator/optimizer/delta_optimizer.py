import time
import logging
import simulator.config as cfg
import simulator.utils.slice_utils as su
from simulator.optimizer.optimizer import run_optimizer, get_active_slices
from simulator.optimizer.delta_lookups import compute_lookups_parallel
from functools import wraps
import numpy as np

logger = logging.getLogger("intsim." + __name__)

def measure_time(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        env = args[0].env  # Assuming the first argument is always the environment

        start_sim_time = env.now
        start_time = time.time()

        result = func(*args, **kwargs)

        end_time = time.time()
        end_sim_time = env.now

        elapsed_time = end_time - start_time
        sim_time_elapsed = end_sim_time - start_sim_time

        logger.info(f"{func.__name__}: {sim_time_elapsed}s sim, {elapsed_time:.6f}s real at t={env.now}")

        return result

    return wrapper


class DeltaOptimizer:
    def __init__(self, env, params, max_runs=1000, timeout=5, initial_timeout=5, budget_factor=1.0):
        self.env = env
        self.params = params
        self.action = self.env.process(self.run())

        # passed by reference so optimizer has access to updated values
        self.slices = params["slices"]
        self.deltas = params["deltas"]
        self.slice_slas = params["slice_slas"]
        self.slice_paths = params["path_map"]
        self.dt = params["diff_stats"]

        # get config values
        self.metrics = cfg.METRIC_LIST
        self.budget_factor = budget_factor
        self.delta_ranges = cfg.delta_ranges
        self.error_tolerances = cfg.error_tolerances
        self.max_per_packet_overhead = cfg.MAX_OVERHEAD_PER_PACKET


        self.initial_timeout = initial_timeout
        self.timeout = timeout
        self.max_runs = max_runs
        

    def run(self):
        yield self.env.timeout(self.initial_timeout)

        while self.max_runs > 0:
            self.run_optimizer()
            self.max_runs -= 1
            yield self.env.timeout(self.timeout)

    @measure_time
    def run_optimizer(self):
        logger.info(f"Running {self.__class__.__name__} at {self.env.now}")
        
    
        active_slices = get_active_slices(self.dt, self.slice_slas)
        if active_slices is None:
            logger.info("No active slices found. Skipping optimization.")
            return
    
        num_slices = len(active_slices.keys())
        logger.info(f"Number of active slices: {num_slices}. Running optimization.")
        num_metrics = len(self.metrics)
        max_overhead = self.max_per_packet_overhead * num_slices * num_metrics
        overhead_budget = max_overhead * self.budget_factor


        summary, metric_dfs, deltas = run_optimizer(
            self.dt,
            active_slices,
            self.slice_paths,
            self.slice_slas,
            self.delta_ranges,
            self.error_tolerances,
            overhead_budget,
            self.metrics
        )


        if summary is not None:
            logger.info(f"Optimal solution found. Total Overhead: {summary['total_overhead']:.2f} | Overhead Budget: {overhead_budget:.2f} | Total Error: {summary['total_error']:.2f}")
        else:
            logger.info("No optimal solution found.")

        if metric_dfs is not None:
            latency_df = metric_dfs["latency"]
            df_str = latency_df.to_string()
            for line in df_str.split("\n"):
                logger.info(line)

        if deltas is not None:
            self.update_deltas(deltas)

    def update_deltas(self, deltas):
        logger.info("Updating deltas.")
        for metric, slice_deltas in deltas.items():
            for slice_name, delta in slice_deltas.items():
                self.deltas[slice_name][metric] = delta
                # logger.info(f"Updating delta for {slice_name} {metric} to {delta}")
