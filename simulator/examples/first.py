"""
This example shows simple packet forwarding.
Network Topology:

    h1 ----- s1 ----- s2 ----- h2

Traffic Flows:
- 1 flow (with 3 pkts) are generated with random source and destination hosts.
"""

import simpy
import logging
import random
from simulator.core.topo import TopoHelper
from simulator.core.flow import FlowHelper
from simulator.core.link import LinkHelper
from simulator.core.receiver import HostReceiver
import simulator.utils.format_utils as fmt
import simulator.utils.log_utils as logutils
import simulator.config as cfg

logger = logging.getLogger("intsim." + __name__)

if __name__ == "__main__":

    env = simpy.Environment()
    logutils.setup_logger(level=logging.INFO)

    # define the link characteristics
    delay_dist = lambda: random.uniform(0.5e-6, 50e-6)  # 0.5-50 us propagation delay
    loss_dist = lambda: random.uniform(0, 0)  # 0% link loss rate
    bandwidth = 1e9  # 1 Gbps link bandwidth
    linkhelper = LinkHelper(env, delay_dist, loss_dist, bandwidth)

    # define the topology
    logger.info("Creating topology")
    topohelper = TopoHelper(
        env,
        linkhelper,
        switches=["s1", "s2"],
        hosts=["h1", "h2"],
        links=[("s1", "s2"), ("s1", "h1"), ("s2", "h2")],
        src_hosts=["h1"],  # traffic sources
        dst_hosts=["h2"],  # traffic destinations
    )

    topo = topohelper.build()
    topo.draw_topo(ports=False)
    switches = [switch for switch in topo.switches.values()]
    hosts = [host for host in topo.hosts.values()]

    pkt_size_dist = lambda: random.randint(64, 1514)  # 64-1514 bytes
    interval_dist = lambda: 1e-3  # 1 packet every 1 ms (1000 packets/s)
    max_packets = 3
    flowhelper = FlowHelper(env, topo, pkt_size_dist, interval_dist, max_packets)
    flows = flowhelper.create_flows(1)

    # create receivers
    for host in hosts:
        host.add_receiver(HostReceiver(env, host))

    logger.info(f"Starting simulation")
    env.run(until=cfg.SIM_TIME_SECONDS)
    logger.info(f"Simulation complete")

    print("\n=== FLOW STATISTICS ===")
    flow_stats = {}
    for flow in flows.values():
        flow_stats[flow.name] = flow.get_stats()
    print(fmt.format_flow_stats(flow_stats))

    print("\n=== RECEIVER STATISTICS ===")
    receiver_stats = {}
    for host in hosts:
        for receiver in host.receivers:
            receiver_stats[receiver.name] = receiver.get_stats()
    print(fmt.format_host_receiver_stats(receiver_stats))

    print("\n=== SWITCH STATISTICS ===")
    switch_stats = {}
    for switch in switches:
        switch_stats[switch.name] = switch.get_stats()
    print(fmt.format_switch_stats(switch_stats))