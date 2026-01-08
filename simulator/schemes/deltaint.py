"""
schemes/deltaint.py

This example (deltaint.py) shows the use of DELTAINT with selective INT.
"""

import simpy
import logging
import random
from simulator.utils.log_utils import setup_logger
from simulator.schemes.utils import setup_network
from simulator.schemes.intpath import monitor_slice_data_rate
from simulator.schemes.utils import (
    show_simulation_stats,
    show_timeline_stats,
    show_overhead_stats,
    show_error_stats,
    show_tolerance_violation_stats,
)
from simulator.core.receiver import SliceReceiver
from simulator.telemetry.intpath import INTPathReceiver
from simulator.telemetry.intpath import MockINTEgressProcessor, MockINTIngressProcessor
from simulator.telemetry.deltaint import (
    DeltaINTEgressProcessor,
    SliceDeltaINTCollector,
    DeltaINTIngressProcessor,
)
from simulator.optimizer.slice_slas import process_slice_slas
import simulator.config as cfg
import simulator.utils.sim_utils as sim
import simulator.utils.key_utils as key_utils
import argparse
import simulator.utils.file_utils as fu
import simulator.utils.workload_utils as workload_utils
import pandas as pd
import ast
import json


logger = logging.getLogger("intsim." + __name__)
random.seed(cfg.RANDOM_SEED)

if __name__ == "__main__":
    parser = argparse.ArgumentParser("Run DeltaINT experiment.")
    parser.add_argument(
        "--experiment_dir", type=str, help="Path to the experiment directory"
    )
    parser.add_argument(
        "--workload", type=str, help="The workload to run", default="TEST_SM"
    )
    parser.add_argument(
        "--deltas",
        type=str,
        help="Default delta values (latency) for each slice type",
        default='{"eMBB": 0.0, "URLLC": 0.0, "mMTC": 0.0}',
    )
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

    collector = SliceDeltaINTCollector(env, slices, slice_slas_df)
    for host in hosts:
        host.add_receiver(SliceReceiver(env, host, slices))
        host.add_receiver(INTPathReceiver(env, host, collector))

    for slice in slices.values():
        slice.show()
        slice.show_traffic_characteristics()

    slice_types = ["eMBB", "URLLC", "mMTC"]
    metrics = ["latency", "loss", "jitter", "flow_size"]
    deltas = {}
    for slice_type in slice_types:
        deltas[slice_type] = {}
        deltas[slice_type]["latency"] = latency_deltas.get(slice_type, 0.0)
        deltas[slice_type]["loss"] = 0.0
        deltas[slice_type]["jitter"] = 0.0
        deltas[slice_type]["flow_size"] = 0.0

    key_generation_strategy = key_utils.SliceScopeKeyGenerationStrategy()

    for switch in switches:
        ingress_processor = DeltaINTIngressProcessor(switch)
        mock_processor = MockINTIngressProcessor(switch)
        switch.add_ingress_processor(ingress_processor)
        switch.add_ingress_processor(mock_processor)

        egress_processor = DeltaINTEgressProcessor(
            switch, deltas, w=500, d=4, key_generation_strategy=key_generation_strategy
        )
        mock_processor = MockINTEgressProcessor(
            switch, w=500, d=4, key_generation_strategy=key_generation_strategy
        )
        switch.add_egress_processor(egress_processor)
        switch.add_egress_processor(mock_processor)

    logger.info(f"{env.now}: Starting simulation")
    # env.process(sim.sim_ticker(env, cfg.SIM_TIME_SECONDS, interval=0.1))
    env.run(until=cfg.SIM_TIME_SECONDS)
    logger.info(f"{env.now}: Simulation complete")

    path_map = collector.real_processor.path_map

    config = {}
    config["scheme"] = "deltaint"
    config["num_slices"] = len(slices)
    config["workload"] = args.workload
    config["sim_time_seconds"] = cfg.SIM_TIME_SECONDS
    config["latency_deltas"] = latency_deltas

    print("=== CONFIG ===")
    print(json.dumps(config, indent=4))

    results = {}
    results["config"] = config
    results["workload"] = args.workload
    results["deltas"] = deltas
    results["slice_slas"] = slice_slas
    results["slice_paths"] = path_map

    show_simulation_stats(results, topo, slices, hosts, collector, verbose=False)
    show_timeline_stats(results, collector, verbose=False)
    show_overhead_stats(results, collector, verbose=False)
    show_tolerance_violation_stats(results, collector, verbose=False)
