import simpy
import networkx as nx
from collections import defaultdict
from simulator.config import SCALE_FACTOR

from simulator.core.topo import TopoHelper
from simulator.core.link import LinkHelper
import simulator.config as cfg

# Define switch tiers
ACCESS = ["s1", "s2", "s3", "s4"]
AGGREGATION = ["s5", "s6", "s7", "s8"]
CORE = ["s11", "s12", "s13"]
ALL_SWITCHES = ACCESS + AGGREGATION + CORE

# Bandwidth tiers (bps)
# 25 Gbps for 100G e2e capacity, 10Gbps for 40G e2e capacity
BW_ACCESS = 10e9 * SCALE_FACTOR
BW_AGG = 40e9 * SCALE_FACTOR
BW_CORE = 100e9 * SCALE_FACTOR


def classify_link_bandwidth(n1, n2):
    nodes = {n1, n2}
    if any(n.startswith("G") for n in nodes):
        return BW_ACCESS
    if "UPF" in nodes:
        return BW_CORE
    if nodes & set(ACCESS) and nodes & set(AGGREGATION):
        return BW_ACCESS
    if nodes & set(AGGREGATION) and nodes & set(CORE):
        return BW_AGG
    if nodes <= set(CORE):
        return BW_CORE
    return BW_ACCESS


def augment_links_with_bandwidth(links):
    return [(u, v, {"bandwidth": classify_link_bandwidth(u, v)}) for (u, v) in links]


def build_metro_topology(env, num_gnbs=6):
    src_hosts = [f"G{i}" for i in range(1, num_gnbs + 1)]
    dst_host = "UPF"
    all_hosts = src_hosts + [dst_host]

    # Host-to-access
    gnb_links = [(gnb, ACCESS[i % len(ACCESS)]) for i, gnb in enumerate(src_hosts)]
    epc_link = (dst_host, "s12")

    # Access-to-aggregation
    access_agg_links = [("s1", "s5"), ("s2", "s6"), ("s3", "s7"), ("s4", "s8")]

    # Aggregation interconnect (ring)
    agg_links = [("s5", "s6"), ("s6", "s7"), ("s7", "s8"), ("s8", "s5")]

    # Aggregation-to-core
    agg_core_links = [("s5", "s11"), ("s6", "s12"), ("s7", "s13"), ("s8", "s11")]

    # Core interconnect
    core_links = [("s11", "s12"), ("s12", "s13"), ("s13", "s11")]

    all_links = gnb_links + [epc_link] + access_agg_links + agg_links + agg_core_links + core_links
    link_tuples = augment_links_with_bandwidth(all_links)

    link_helper = LinkHelper(env, lambda: 1e-3, lambda: 0.0, BW_CORE)
    topo = TopoHelper(env, link_helper, ALL_SWITCHES, all_hosts, link_tuples, src_hosts, [dst_host])
    return topo.build()


def compute_max_flow_capacity(topo):
    G_flow = nx.Graph()
    G_flow.add_nodes_from(topo.G.nodes())

    # Add edges with capacities
    for u, v, data in topo.G.edges(data=True):
        G_flow.add_edge(u, v, capacity=data.get("bandwidth", BW_CORE))

    # Add super-source connected to all gNBs
    super_source = "SUPER_SOURCE"
    G_flow.add_node(super_source)
    for gnb in topo.src_hosts:
        G_flow.add_edge(super_source, gnb, capacity=float("inf"))

    # Compute max flow
    try:
        max_flow_value, flow_dict = nx.maximum_flow(G_flow, super_source, "UPF")
        return max_flow_value, flow_dict
    except nx.NetworkXError as e:
        print(f"[Error] Max flow computation failed: {e}")
        return 0, {}


def analyze_link_utilization(topo, flow_dict):
    G = nx.Graph()
    for u, v, data in topo.G.edges(data=True):
        G.add_edge(u, v, bandwidth=data["bandwidth"])

    link_util = {}
    for u in flow_dict:
        for v in flow_dict[u]:
            if flow_dict[u][v] > 0 and G.has_edge(u, v):
                flow = flow_dict[u][v]
                cap = G[u][v]["bandwidth"]
                util = flow / cap
                link_util[tuple(sorted([u, v]))] = {
                    "flow": flow,
                    "capacity": cap,
                    "utilization": util,
                }
    return link_util


if __name__ == "__main__":
    env = simpy.Environment()
    topo = build_metro_topology(env, num_gnbs=6)
    topo.draw_topo_5g()

    print("\n=== Max Flow Capacity Analysis ===")
    max_flow, flow_dict = compute_max_flow_capacity(topo)
    print(f"Max aggregate capacity to UPF: {max_flow / 1e9:.2f} Gbps")

    link_util = analyze_link_utilization(topo, flow_dict)
    print("\nBottleneck links (>80% utilization):")
    for (u, v), info in link_util.items():
        if info["utilization"] > 0.8:
            print(f"  {u}–{v}: {info['flow']/1e9:.2f}/{info['capacity']/1e9:.2f} Gbps ({info['utilization']:.1%})")
