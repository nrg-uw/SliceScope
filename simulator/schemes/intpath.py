"""
schemes/intpath.py

This experiment (intpath.py) shows the use of INTPath.
INTPath uses the slicescope headers for fair comparison.
It also uses a hash table to maintain state (for metrics such as loss and jitter), but does not do selective INT.
"""

import simpy
import logging
import random
from simulator.utils.log_utils import setup_logger
from simulator.schemes.utils import setup_network
from simulator.schemes.utils import (
    show_simulation_stats,
    show_timeline_stats,
    show_overhead_stats,
    show_error_stats,
    show_tolerance_violation_stats,
)
from simulator.core.receiver import SliceReceiver
from simulator.optimizer.slice_slas import process_slice_slas
from simulator.telemetry.intpath import (
    INTEgressProcessor,
    INTPathIngressProcessor,
    SliceINTCollector,
    INTPathReceiver,
)
from simulator.telemetry.intpath import MockINTEgressProcessor, MockINTIngressProcessor
from simulator.utils import format_utils as fmt
import simulator.config as cfg
import simulator.utils.sim_utils as sim
import simulator.utils.key_utils as key_utils
import argparse
import simulator.utils.file_utils as fu
import simulator.utils.workload_utils as workload_utils
import json
from natsort import natsorted


logger = logging.getLogger("intsim." + __name__)
random.seed(cfg.RANDOM_SEED)


# def monitor_slice_data_rate(env, slices, interval=1.0):
#     """Print compact data rate (Mbps) per slice type every `interval` seconds."""
#     import sys

#     while True:
#         bytes_per_type = {}
#         for s in slices.values():
#             if not s.is_active():
#                 continue
#             bytes_per_type.setdefault(s.type, 0)
#             bytes_per_type[s.type] += s.generated_bytes

#         # Format one-liner summary
#         summary = " | ".join(
#             f"{stype}: {(b * 8 / (1e6 * interval)):.2f} Mbps" for stype, b in sorted(bytes_per_type.items())
#         )
#         print(f"\n[t={env.now:.1f}s] {summary}", file=sys.stderr)
#         # logger.info(f"[t={env.now:.1f}s] {summary}")

#         # Reset counters
#         for s in slices.values():
#             s.generated_bytes = 0

#         yield env.timeout(interval)


def monitor_slice_data_rate(env, slices, interval=1.0):
    """Print rich slice-type summary every `interval` seconds."""
    while True:
        slice_stats = {}
        total_packets = 0
        total_bytes = 0

        for s in slices.values():
            if not s.is_active():
                continue
            stype = s.type
            slice_stats.setdefault(stype, {"count": 0, "packets": 0, "bytes": 0})
            stats = slice_stats[stype]
            stats["count"] += 1
            stats["packets"] += s.generated_packets_interval
            stats["bytes"] += s.generated_bytes_interval

            # track global totals
            total_packets += s.generated_packets_interval
            total_bytes += s.generated_bytes_interval

        progress = 100 * env.now / cfg.SIM_TIME_SECONDS
        print(f"[{env.now:6.2f}] Simulation Progress: {progress:5.1f}%")
        for stype in sorted(slice_stats.keys()):
            stats = slice_stats[stype]
            count = stats["count"]
            pps = stats["packets"] / interval
            bps = stats["bytes"] * 8 / interval
            avg_size = stats["bytes"] / stats["packets"] if stats["packets"] > 0 else 0
            per_slice_pps = pps / count if count else 0
            per_slice_bps = bps / count if count else 0
            print(
                f"{stype:<6} [{count:>2}] "
                f"{pps/1e6:6.2f} Mpps  {bps/1e9:6.2f} Gbps  "
                f"avg:{avg_size:6.0f} B  "
                f"per-slice:{per_slice_pps/1e3:7.1f} Kpps  {per_slice_bps/1e6:8.1f} Mbps"
            )

        if total_packets > 0:
            total_avg_size = total_bytes / total_packets
            print(
                f"TOTAL     {total_packets/interval/1e6:6.2f} Mpps  {total_bytes*8/interval/1e9:6.2f} Gbps  avg:{total_avg_size:6.0f} B"
            )

        # Reset interval counters
        for s in slices.values():
            s.generated_packets_interval = 0
            s.generated_bytes_interval = 0

        yield env.timeout(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser("Run intpath experiment.")
    parser.add_argument(
        "--experiment_dir", type=str, help="Path to the experiment directory"
    )
    parser.add_argument(
        "--workload", type=str, help="The workload to run", default="TEST_SM"
    )
    parser.add_argument(
        "--delta", type=float, help="The default delta value", default=0.0
    )
    args = parser.parse_args()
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

    collector = SliceINTCollector(env, slices, slice_slas_df)

    for host in hosts:
        host.add_receiver(SliceReceiver(env, host, slices))
        host.add_receiver(INTPathReceiver(env, host, collector))

    for slice in slices.values():
        slice.show()
        slice.show_traffic_characteristics()

    key_generation_strategy = key_utils.SliceScopeKeyGenerationStrategy()

    for switch in switches:
        ingress_processor = INTPathIngressProcessor(switch)
        mock_processor = MockINTIngressProcessor(
            switch
        )  # mock INT for computing INT accuracy

        switch.add_ingress_processor(ingress_processor)
        switch.add_ingress_processor(mock_processor)

        egress_processor = INTEgressProcessor(
            switch, w=500, d=4, key_generation_strategy=key_generation_strategy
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
    config["scheme"] = "intpath"
    config["num_slices"] = len(slices)
    config["workload"] = args.workload
    config["sim_time_seconds"] = cfg.SIM_TIME_SECONDS
    config["delta"] = args.delta

    print("=== CONFIG ===")
    print(json.dumps(config, indent=4))

    results = {}
    results["config"] = config
    results["workload"] = args.workload
    results["delta"] = args.delta
    results["slice_slas"] = slice_slas
    results["slice_paths"] = path_map

    show_simulation_stats(results, topo, slices, hosts, collector, verbose=False)
    show_timeline_stats(results, collector, verbose=False)
    show_overhead_stats(results, collector, verbose=False)
    show_tolerance_violation_stats(results, collector, verbose=False)
