import simpy
import networkx as nx
from collections import defaultdict

from simulator.core.topo import TopoHelper
from simulator.core.link import LinkHelper
import simulator.config as cfg
from simulator.config import SCALE_FACTOR

# Define switch tiers
ACCESS_SWITCHES = {"s1", "s2", "s3", "s4", "s15"}
AGG_SWITCHES = {"s5", "s6", "s7", "s8", "s9"}
CORE_SWITCHES = {"s10", "s11", "s12", "s13", "s14"}

# Bandwidth tiers (bps)
# 10Gbps for 60G e2e capacity, 25Gbps for 100G e2e capacity
BW_ACCESS = 25e9 * SCALE_FACTOR
BW_AGG = 40e9 * SCALE_FACTOR
BW_CORE = 100e9 * SCALE_FACTOR


# gNB to access switch mapping
access_assignment = {
    "G1": "s1",
    "G2": "s2",
    "G3": "s3",
    "G4": "s4",
    "G5": "s15",
    "G6": "s8",
    "G7": "s9",
    "G8": "s5",
}


def classify_link_bandwidth(n1, n2):
    nodes = {n1, n2}
    if any(n.startswith("G") for n in nodes):
        return BW_ACCESS
    if "UPF" in nodes:
        return BW_CORE
    if nodes & ACCESS_SWITCHES and nodes & AGG_SWITCHES:
        return 25e9
    if nodes & AGG_SWITCHES and nodes & CORE_SWITCHES:
        return BW_AGG
    if nodes <= CORE_SWITCHES:
        return BW_CORE
    return BW_ACCESS


def augment_links_with_bandwidth(links):
    return [(u, v, {"bandwidth": classify_link_bandwidth(u, v)}) for (u, v) in links]


def build_telecom_topology(env, num_gnbs=6):
    src_hosts = [f"G{i}" for i in range(1, num_gnbs + 1)]
    dst_host = "UPF"
    all_hosts = src_hosts + [dst_host]
    switches = [f"s{i}" for i in range(1, 16)]

    gnb_links = [(gnb, access_assignment[gnb]) for gnb in src_hosts]
    upf_link = (dst_host, "s14")

    base_links = [
        ("s1", "s7"),
        ("s1", "s9"),
        ("s2", "s9"),
        ("s2", "s3"),
        ("s3", "s5"),
        ("s4", "s6"),
        ("s4", "s5"),
        ("s5", "s10"),
        ("s6", "s11"),
        ("s7", "s10"),
        ("s8", "s9"),
        ("s8", "s14"),
        ("s9", "s10"),
        ("s9", "s12"),
        ("s10", "s11"),
        ("s11", "s12"),
        ("s11", "s13"),
        ("s12", "s13"),
        ("s13", "s14"),
        ("s13", "s15"),
        ("s14", "s15"),
    ]

    all_links = gnb_links + [upf_link] + base_links
    link_tuples = augment_links_with_bandwidth(all_links)

    link_helper = LinkHelper(env, lambda: 1e-3, lambda: 0.0, BW_CORE)

    topo = TopoHelper(
        env=env,
        link_helper=link_helper,
        switches=switches,
        hosts=all_hosts,
        links=link_tuples,
        src_hosts=src_hosts,
        dst_hosts=[dst_host],
    )

    return topo.build()


def compute_max_flow_capacity(topo):
    G = nx.Graph()
    G.add_nodes_from(topo.G.nodes())

    for u, v, data in topo.G.edges(data=True):
        G.add_edge(u, v, capacity=data["bandwidth"])

    super_source = "SUPER_SOURCE"
    G.add_node(super_source)
    for gnb in topo.src_hosts:
        G.add_edge(super_source, gnb, capacity=float("inf"))

    try:
        flow_value, flow_dict = nx.maximum_flow(G, super_source, "UPF")
        return flow_value, flow_dict
    except nx.NetworkXError as e:
        print(f"[Error] Max flow computation failed: {e}")
        return 0, {}


def analyze_link_utilization(topo, flow_dict):
    G = nx.Graph()
    for u, v, data in topo.G.edges(data=True):
        G.add_edge(u, v, bandwidth=data["bandwidth"])

    link_utilization = {}
    for u in flow_dict:
        for v in flow_dict[u]:
            if flow_dict[u][v] > 0 and G.has_edge(u, v):
                cap = G[u][v]["bandwidth"]
                link_utilization[tuple(sorted((u, v)))] = {
                    "flow": flow_dict[u][v],
                    "capacity": cap,
                    "utilization": flow_dict[u][v] / cap,
                }
    return link_utilization


if __name__ == "__main__":
    env = simpy.Environment()
    topo = build_telecom_topology(env, num_gnbs=6)
    topo.draw_topo_5g()  # Optional visualization

    print("\n=== Telecom Italia Topology: Max Flow Analysis ===")
    max_flow, flow_dict = compute_max_flow_capacity(topo)
    print(f"Max aggregate capacity to UPF: {max_flow / 1e9:.2f} Gbps")

    link_util = analyze_link_utilization(topo, flow_dict)
    print("\nBottleneck links (>80% utilization):")
    for (u, v), info in link_util.items():
        if info["utilization"] > 0.8:
            print(f"  {u}–{v}: {info['flow']/1e9:.2f}/{info['capacity']/1e9:.2f} Gbps ({info['utilization']:.1%})")
