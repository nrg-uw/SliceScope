"""
schemes/slicescope.py

This example (intpath.py) shows the use of PER-HOP INT.
"""

import argparse
import logging
import random

import pandas as pd
import simpy
from tabulate import tabulate

import simulator.config as cfg
import simulator.utils.file_utils as fu
import simulator.utils.key_utils as key_utils
import simulator.utils.sim_utils as sim
import simulator.utils.timeline_utils as tu
from simulator.core.receiver import SliceReceiver
from simulator.schemes.utils import setup_network
from simulator.telemetry.int.collector import SliceVanillaINTCollector
from simulator.telemetry.int.processor import (
    VanillaINTEgressProcessor,
    VanillaINTIngressProcessor,
)
from simulator.telemetry.int.receiver import VanillaINTReceiver
from simulator.utils import format_utils as fmt
from simulator.utils.log_utils import setup_logger
import simulator.utils.workload_utils as workload_utils

logger = logging.getLogger("intsim." + __name__)
random.seed(cfg.RANDOM_SEED)

if __name__ == "__main__":
    parser = argparse.ArgumentParser("Run int experiment.")
    parser.add_argument(
        "--experiment_dir", type=str, help="Path to the experiment directory"
    )
    parser.add_argument(
        "--workload", type=str, help="The workload to run", default="TEST_SM"
    )
    args = parser.parse_args()
    workload_utils.apply_workload_settings(args.workload)
    env = simpy.Environment()
    log_file_name = f"logs/int_{args.workload}.log"
    setup_logger(level=logging.DEBUG, log_file=log_file_name, console=False)

    topo, switches, hosts, slices = setup_network(env)

    collector = SliceVanillaINTCollector(env, slices)
    for host in hosts:
        host.add_receiver(SliceReceiver(env, host, slices))
        host.add_receiver(VanillaINTReceiver(env, host, collector))

    for slice_name in slices.values():
        slice_name.show()
        slice_name.show_traffic_characteristics()

    key_generation_strategy = key_utils.SliceScopeKeyGenerationStrategy()

    for switch in switches:
        ingress_processor = VanillaINTIngressProcessor(switch)
        switch.add_ingress_processor(ingress_processor)

        egress_processor = VanillaINTEgressProcessor(
            switch, w=500, d=4, key_generation_strategy=key_generation_strategy
        )
        switch.add_egress_processor(egress_processor)

    logger.info(f"{env.now}: Starting simulation")
    env.process(sim.sim_ticker(env, cfg.SIM_TIME_SECONDS, interval=0.1))

    env.run(until=cfg.SIM_TIME_SECONDS)
    logger.info(f"{env.now}: Simulation complete")

    print("\n=== SLICE TX STATISTICS ===")
    slice_stats = {}
    for slice_name in slices.values():
        slice_stats[slice_name.name] = slice_name.get_stats()
    print(fmt.format_slice_stats(slice_stats))

    print("\n=== RECEIVER STATISTICS ===")
    receiver_stats = {}
    for host in hosts:
        receiver = host.receivers[0]
        for slice_receiver in receiver.receivers.values():
            stats = slice_receiver.get_stats()
            if stats and stats["rx_packets"] > 0:
                receiver_stats[slice_receiver.name] = stats
    print(fmt.format_slice_receiver_stats(receiver_stats))

    print("\n=== SWITCH STATISTICS ===")
    switch_stats = {}
    for switch in switches:
        stats = switch.get_stats()
        if stats and stats["rx_packets"] > 0:
            switch_stats[switch.name] = stats
    print(fmt.format_switch_stats(switch_stats))

    print("\n=== COLLECTOR STATS ===")
    int_stats = collector.get_stats()
    print(fmt.format_collector_stats(int_stats, by_slices=True))

    print("\n=== TIMELINE STATS ===")
    timeline_stats = collector.real_processor.get_timeline_stats()
    print(fmt.format_timeline_stats(timeline_stats, by_slices=True))

    print("\n=== OVERHEAD ===")
    overhead = collector.get_overhead()
    print(overhead)
    overhead_latency = collector.get_overhead_per_metric(metric="latency")
    print(overhead_latency)

    print("\n=== HOP TELEMETRY ===")
    hop_telemetry_dfs = collector.create_hop_telemetry_timeline()
    # print(hop_telemetry_dfs["slice1"])
