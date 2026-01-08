import random
import simulator.config as cfg

from simulator.core.topo import TopoHelper
from simulator.core.link import LinkHelper
from simulator.core.slice import SliceHelper
import pandas as pd
from natsort import natsorted

import networkx as nx
from itertools import combinations
from simulator.core.topo_italia import build_telecom_topology
from simulator.core.topo_metro import build_metro_topology
from simulator.config import TOPOLOGY


def setup_network(env, draw=False):
    rng = random.Random(cfg.RANDOM_SEED)
    delay_dist = lambda: rng.uniform(0, cfg.LINK_DELAY)
    loss_dist = lambda: rng.uniform(0, cfg.LINK_LOSS)
    bandwidth = cfg.LINK_BANDWIDTH
    linkhelper = LinkHelper(env, delay_dist, loss_dist, bandwidth)

    # topohelper = TopoHelper(
    #     env,
    #     linkhelper,
    #     switches=["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "s12", "s13", "s14", "s15"],
    #     hosts=["h1", "h2", "h3", "h4"],
    #     links=[
    #         ("h1", "s5"),
    #         ("h2", "s1"),
    #         ("h3", "s4"),
    #         ("h4", "s15"),
    #         ("s1", "s7"),
    #         ("s1", "s9"),
    #         ("s2", "s9"),
    #         ("s2", "s3"),
    #         ("s3", "s5"),
    #         ("s4", "s6"),
    #         ("s4", "s5"),
    #         ("s5", "s10"),
    #         ("s6", "s11"),
    #         ("s7", "s10"),
    #         ("s8", "s9"),
    #         ("s8", "s14"),
    #         ("s9", "s10"),
    #         ("s9", "s12"),
    #         ("s10", "s11"),
    #         ("s11", "s12"),
    #         ("s11", "s13"),
    #         ("s12", "s13"),
    #         ("s13", "s14"),
    #         ("s13", "s15"),
    #         ("s14", "s15"),
    #     ],
    #     src_hosts=["h1", "h2", "h3"],  # traffic sources
    #     dst_hosts=["h4"],  # traffic destinations
    # )

    if TOPOLOGY == "Italia":
        topo = build_telecom_topology(env, num_gnbs=6)
    elif TOPOLOGY == "Metro":
        topo = build_metro_topology(env, num_gnbs=6)
    else:
        raise ValueError(f"Unknown topology: {TOPOLOGY}")
    if draw:
        topo.draw_topo(ports=False)
    switches = [switch for switch in topo.switches.values()]
    hosts = [host for host in topo.hosts.values()]

    slice_helper = SliceHelper(
        env, topo, duration=cfg.SIM_TIME_SECONDS, arrival_rate=cfg.SLICE_ARRIVAL_RATE, duration_mean=cfg.SLICE_DURATION
    )
    slices = slice_helper.create_slices(
        num_slices=cfg.NUM_SLICES,
        num_flows_per_slice=lambda: random.randint(1, cfg.MAX_FLOWS_PER_SLICE),
        max_packets_per_flow=cfg.MAX_PACKETS_PER_FLOW,
        slice_type_probabilities=cfg.SLICE_TYPE_PROBABILITIES,
    )

    return topo, switches, hosts, slices


def save_dt_periodically(env, switches, storage, interval=1):
    """
    Collects dt for all switches at every interval and stores them.
    Args:
        env: simpy Environment.
        switches: List of switches.
        storage: Dictionary to store dt.
        interval: Time interval for saving stats (default 1 second).
    """
    while True:
        timestamp = env.now
        storage[timestamp] = {}
        for switch in switches:
            egress_processor = switch.egress_processors[0]
            switch_stats_processor = egress_processor.stats_processor
            storage[timestamp][switch.name] = dict(switch_stats_processor.diff_stats)
        yield env.timeout(interval)


def show_simulation_stats(results, topo, slices, hosts, collector, verbose=False):

    slice_stats = {}
    for slice in slices.values():
        slice_stats[slice.name] = slice.get_stats()

    slice_stats_df = pd.DataFrame.from_dict(slice_stats).T
    slice_stats_df = slice_stats_df.reindex(natsorted(slice_stats_df.index))
    results["slice_stats_df"] = slice_stats_df

    receiver_stats = {}
    for host in hosts:
        receiver = host.receivers[0]
        for slice_receiver in receiver.receivers.values():
            stats = slice_receiver.get_stats()
            if stats and stats["rx_packets"] > 0:
                receiver_stats[slice_receiver.name] = stats

    receiver_stats_df = pd.DataFrame.from_dict(receiver_stats).T
    receiver_stats_df = receiver_stats_df.reindex(natsorted(receiver_stats_df.index))
    results["receiver_stats_df"] = receiver_stats_df

    total_data_rate_mbps = slice_stats_df["data_rate_mbps"].sum()
    total_tx_packets = slice_stats_df["tx_packets"].sum()
    total_data_rate_pps = total_tx_packets / cfg.SIM_TIME_SECONDS

    total_rx_data_rate_mbps = receiver_stats_df["data_rate_mbps"].sum()
    total_rx_packets = receiver_stats_df["rx_packets"].sum()
    total_rx_data_rate_pps = total_rx_packets / cfg.SIM_TIME_SECONDS

    collector_stats = collector.get_stats()
    collector_stats_df = pd.DataFrame.from_dict(collector_stats).T
    collector_stats_df = collector_stats_df.reindex(natsorted(collector_stats_df.index))
    results["collector_stats_df"] = collector_stats_df
    total_collector_stats = collector_stats_df.drop(columns=["slice_type"]).mean(axis=0)

    print("\n=== TX SUMMARY ===")
    print(f"Number of slices: {len(slices)}")
    print(f"Total data rate (Gbps): {total_data_rate_mbps / 1000:.2f}")
    print(f"Total data rate (pps): {total_data_rate_pps:.2f}")

    network_capacity_gbps = compute_e2e_network_capacity(topo)
    print(f"Network capacity (Gbps): {network_capacity_gbps:.2f}")
    total_data_rate_gbps = total_data_rate_mbps / 1000
    print(f"Network load: {total_data_rate_gbps / network_capacity_gbps:.2f}")

    print("\n=== RX SUMMARY ===")
    print(f"Total RX data rate (Gbps): {total_rx_data_rate_mbps / 1000:.2f}")
    print(f"Total RX data rate (pps): {total_rx_data_rate_pps:.2f}")

    print("\n=== COLLECTOR SUMMARY ===")
    print(total_collector_stats.to_string())

    if verbose:
        print("\n=== SLICE TX STATS ===")
        print(slice_stats_df)
        print("\n=== RECEIVER STATS ===")
        print(receiver_stats_df)
        print("\n=== COLLECTOR STATS ===")
        print(collector_stats_df)

    print("\n=== SLICE TX STATS ===")
    tx_grouped_mean = slice_stats_df.groupby("type").mean()
    print(tx_grouped_mean.to_string())

    print("\n=== SLICE RX STATS ===")
    rx_grouped_mean = receiver_stats_df.groupby("type").mean()
    print(rx_grouped_mean.to_string())


def show_timeline_stats(results, collector, verbose=False):
    timeline_stats = collector.real_processor.get_timeline_stats()
    timeline_stats_df = pd.DataFrame.from_dict(timeline_stats).T
    timeline_stats_df = timeline_stats_df.reindex(natsorted(timeline_stats_df.index))
    results["timeline_stats_df"] = timeline_stats_df
    timeline_stats_grouped = timeline_stats_df.groupby("slice_type").mean()

    print("\n=== TIMELINE STATS ===")
    if verbose:
        print(timeline_stats_df)
    else:
        print(timeline_stats_grouped.to_string())


def show_overhead_stats(results, collector, verbose=False):
    overhead = collector.get_overhead_metric(metric="latency")
    overhead_df = pd.DataFrame.from_dict(overhead).T
    overhead_df = overhead_df.reindex(natsorted(overhead_df.index))
    results["overhead_df"] = overhead_df
    overhead_stats = overhead_df.drop(columns=["slice_type", "pkt_size_bytes"]).mean(axis=0)

    print("\n=== OVERHEAD STATS ===")
    if verbose:
        print(overhead_df)
    else:
        print(overhead_stats.to_string())


def show_error_stats(results, collector, verbose=False):
    error_stats = collector.get_error_metric("latency")
    error_stats_df = pd.DataFrame.from_dict(error_stats).T
    error_stats_df = error_stats_df.reindex(natsorted(error_stats_df.index))
    results["error_stats_df"] = error_stats_df
    error_stats = error_stats_df.drop(columns=["slice_type"]).mean(axis=0)

    print("\n=== ERROR STATS ===")
    if verbose:
        print(error_stats_df)
    else:
        print(error_stats.to_string())


def show_tolerance_violation_stats(results, collector, verbose=False):
    tolerance_violations = collector.get_tolerance_violations_metric("latency")
    tolerance_violations_df = pd.DataFrame.from_dict(tolerance_violations).T
    tolerance_violations_df = tolerance_violations_df.reindex(natsorted(tolerance_violations_df.index))
    results["tolerance_violations_df"] = tolerance_violations_df
    tolerance_violations = tolerance_violations_df.drop(columns=["slice_type"]).mean(axis=0)
    tolerance_violations_grouped = tolerance_violations_df.groupby("slice_type").mean()

    print("\n=== TOLERANCE VIOLATIONS ===")
    if verbose:
        print(tolerance_violations_grouped.to_string())
    else:
        print(tolerance_violations.to_string())


def compute_e2e_network_capacity(topo):
    paths = nx.shortest_path(topo.G, weight="weight")
    for src, dst in zip(topo.src_hosts, topo.dst_hosts):
        path = paths[src][dst]
        print(f"Path from {src} to {dst}: {path}")

    for src, dst in zip(topo.src_hosts, topo.dst_hosts):
        path = paths[src][dst]
        bottleneck = min(topo.G[u][v]["weight"] for u, v in zip(path, path[1:]))

    bottleneck_capacity_gbps = cfg.LINK_BANDWIDTH * bottleneck / 1e9  # since bandwidth is in Gbps
    return bottleneck_capacity_gbps


if __name__ == "__main__":
    import simpy

    env = simpy.Environment()
    topo, switches, hosts, slices = setup_network(env)
    print(f"Number of slices: {len(slices)}")
