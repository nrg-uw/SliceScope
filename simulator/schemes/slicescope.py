"""
schemes/slicescope.py

This example (slicescope.py) shows the use of SLICESCOPE with selective INT.
"""

import argparse
import logging
import os
import random

import pandas as pd
import simpy
from natsort import natsorted
from tabulate import tabulate
from simulator.config import TRACE_E2E_LATENCY

import simulator.config as cfg
import simulator.utils.file_utils as fu
import simulator.utils.key_utils as key_utils
import simulator.utils.sim_utils as sim
import simulator.utils.timeline_utils as tu
import simulator.utils.workload_utils as workload_utils
from simulator.optimizer.delta_optimizer import DeltaOptimizer
from simulator.optimizer.slice_slas import process_slice_slas
from simulator.core.receiver import SliceReceiver
from simulator.schemes.utils import setup_network
from simulator.schemes.utils import (
    show_simulation_stats,
    show_timeline_stats,
    show_overhead_stats,
    show_error_stats,
    show_tolerance_violation_stats,
)
from simulator.schemes.utils import save_dt_periodically
from simulator.telemetry.intpath import (
    INTPathReceiver,
    MockINTEgressProcessor,
    MockINTIngressProcessor,
)
from simulator.telemetry.slicescope import (
    SlicescopeCollector,
    SlicescopeEgressProcessor,
    SlicescopeIngressProcessor,
)
from simulator.telemetry.slicescope import utils as slicescope_utils
from simulator.utils import format_utils as fmt
from simulator.schemes.intpath import monitor_slice_data_rate
from simulator.utils.log_utils import setup_logger
import ast
import json

logger = logging.getLogger("intsim." + __name__)
random.seed(cfg.RANDOM_SEED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser("Run slicescope experiment.")
    parser.add_argument(
        "--experiment_dir",
        type=str,
        help="Path to the experiment directory",
        required=True,
    )
    parser.add_argument(
        "--workload",
        type=str,
        help="Workload to run (e.g., TEST_SM (default), BAL etc.)",
        default="TEST_SM",
    )
    parser.add_argument(
        "--deltas",
        type=str,
        help="Default delta values (latency) for each slice type",
        default='{"eMBB": 0.0, "URLLC": 0.0, "mMTC": 0.0}',
    )
    parser.add_argument(
        "--optimizer_enabled",
        action="store_true",
        help="Enable the optimizer",
        default=False,
    )
    parser.add_argument(
        "--optimizer_timeout", type=int, help="The timeout for the optimizer", default=1
    )
    parser.add_argument(
        "--initial_timeout",
        type=int,
        help="The initial timeout for the optimizer",
        default=1,
    )
    parser.add_argument(
        "--budget_factor",
        type=float,
        help="The budget factor for the optimizer",
        default=0.5,
    )
    parser.add_argument("--save_dt", action="store_true", help="Save dt periodically")
    parser.add_argument("--save_timeline", action="store_true", help="Save timeline")
    args = parser.parse_args()

    latency_deltas = ast.literal_eval(args.deltas)
    workload_utils.apply_workload_settings(args.workload)
    env = simpy.Environment()

    log_file = f"{args.experiment_dir}/sim.log"
    setup_logger(level=logging.DEBUG, log_file=log_file, console=False)

    topo, switches, hosts, slices = setup_network(env)
    env.process(monitor_slice_data_rate(env, slices, interval=0.05))

    slice_slas = {}
    for slice_name, slice in slices.items():
        sla = slice.sla
        slice_slas[slice_name] = sla

    slice_slas_df = process_slice_slas(slice_slas)
    collector = SlicescopeCollector(env, slices, slice_slas_df)

    for host in hosts:
        host.add_receiver(SliceReceiver(env, host, slices))
        host.add_receiver(INTPathReceiver(env, host, collector))

    for slice_name in slices.values():
        slice_name.show()
        slice_name.show_traffic_characteristics()

    slice_types = ["eMBB", "URLLC", "mMTC"]
    metrics = ["latency", "loss", "jitter", "flow_size"]
    initial_deltas = {}
    for slice_type in slice_types:
        initial_deltas[slice_type] = {}
        initial_deltas[slice_type]["latency"] = latency_deltas.get(slice_type, 0.0)
        initial_deltas[slice_type]["loss"] = 0.0
        initial_deltas[slice_type]["jitter"] = 0.0
        initial_deltas[slice_type]["flow_size"] = 0.0

    deltas = slicescope_utils.create_initial_deltas_for_each_slice(
        slices, initial_deltas
    )
    key_generation_strategy = key_utils.SliceScopeKeyGenerationStrategy()

    for switch in switches:
        ingress_processor = SlicescopeIngressProcessor(switch)
        mock_processor = MockINTIngressProcessor(switch)
        switch.add_ingress_processor(ingress_processor)
        switch.add_ingress_processor(mock_processor)

        egress_processor = SlicescopeEgressProcessor(
            switch,
            deltas,
            w=500,
            d=4,
            key_generation_strategy=key_generation_strategy,
            optimizer_timeout=args.optimizer_timeout,
        )
        mock_processor = MockINTEgressProcessor(
            switch, w=500, d=4, key_generation_strategy=key_generation_strategy
        )
        switch.add_egress_processor(egress_processor)
        switch.add_egress_processor(mock_processor)

    logger.info(f"{env.now}: Starting simulation")
    # env.process(sim.sim_ticker(env, cfg.SIM_TIME_SECONDS, interval=0.1))

    path_map = collector.real_processor.path_map

    diff_stats = {}
    for switch in switches:
        slicescope_egress_processor = switch.egress_processors[0]
        switch_stats_processor = slicescope_egress_processor.stats_processor
        diff_stats[switch.name] = switch_stats_processor.diff_stats

    params = {}
    params["slices"] = slices
    params["deltas"] = deltas
    params["slice_slas"] = slice_slas
    params["path_map"] = path_map
    params["diff_stats"] = diff_stats

    dt_storage = {}  # store dt for creating timeline
    if args.save_dt:
        env.process(
            save_dt_periodically(
                env, switches, dt_storage, interval=args.optimizer_timeout
            )
        )

    if args.optimizer_enabled:
        optimizer = DeltaOptimizer(
            env,
            params,
            timeout=args.optimizer_timeout,
            initial_timeout=args.initial_timeout,
            budget_factor=args.budget_factor,
            max_runs=1000,
        )

    # table miss
    switch_dict = {}
    for switch in switches:
        switch_dict[switch.name] = switch

    for switch in switches:
        slicescope_egress_processor = switch.egress_processors[0]
        slicescope_egress_processor.switch_dict = switch_dict

    env.run(until=cfg.SIM_TIME_SECONDS)
    logger.info(f"{env.now}: Simulation complete")

    path_map = collector.real_processor.path_map
    # print(path_map)

    config = {}
    config["scheme"] = "slicescope"
    config["num_slices"] = len(slices)
    config["workload"] = args.workload
    config["sim_time_seconds"] = cfg.SIM_TIME_SECONDS
    config["latency_deltas"] = latency_deltas
    config["optimizer_enabled"] = args.optimizer_enabled
    config["optimizer_timeout"] = args.optimizer_timeout
    config["initial_timeout"] = args.initial_timeout
    config["budget_factor"] = args.budget_factor

    print("=== CONFIG ===")
    print(json.dumps(config, indent=4))

    results = {}
    results["config"] = config
    results["workload"] = args.workload
    results["deltas"] = deltas
    results["slice_slas"] = slice_slas
    results["slice_paths"] = path_map
    results["dt_storage"] = dt_storage

    if TRACE_E2E_LATENCY:
        measured_latencies = {slice_name: [] for slice_name in slices}
        actual_latencies = {slice_name: [] for slice_name in slices}
        for slice_name in slices:
            measured_latencies[slice_name] = collector.real_processor.telemetry_data[
                slice_name
            ]["latency"]
            actual_latencies[slice_name] = collector.mock_processor.telemetry_data[
                slice_name
            ]["latency"]

        results["timeline"] = {
            "measured_latencies": measured_latencies,
            "actual_latencies": actual_latencies,
        }
        timeline_path = os.path.join(args.experiment_dir, "timeline.pkl")
        fu.dump_experiment_data(
            results["timeline"], args.experiment_dir, "timeline.pkl"
        )

    show_simulation_stats(results, topo, slices, hosts, collector, verbose=False)
    show_timeline_stats(results, collector, verbose=False)
    show_overhead_stats(results, collector, verbose=False)
    show_tolerance_violation_stats(results, collector, verbose=False)
