"""
This example shows working of the queuing mechanism and packet tx/rx stats for each switch.
Tree topology with 3 switches and 5 hosts.
Detailed logging is enabled for switches, ports, and links.
"""
import simpy
import logging
import random
from simulator.core.topo import TopoHelper
from simulator.core.flow import FlowHelper
from simulator.core.link import LinkHelper
from simulator.core.receiver import FlowReceiver
from simulator.utils import format_utils as fmt
from simulator.utils.log_utils import setup_logger
import simulator.config as cfg

logger = logging.getLogger("intsim." + __name__)

if __name__ == "__main__":

    env = simpy.Environment()
    setup_logger(level=logging.INFO)

    delay_dist = lambda: random.uniform(0.5e-6, 50e-6)  # 0.5-50 us propagation delay
    loss_dist = lambda: random.uniform(0, 0.1)  # 0-10% loss rate
    # bandwidth = 1e9  # 1 Gbps link bandwidth
    bandwidth = 10e6  # 100 Mbps link bandwidth
    linkhelper = LinkHelper(env, delay_dist, loss_dist, bandwidth)

    logger.info("Creating topology")
    topohelper = TopoHelper(
        env,
        linkhelper,
        switches=["s1", "s2", "s3"],
        hosts=["h1", "h2", "h3", "h4", "h5"],
        links=[("h1", "s1"), ("h2", "s1"), ("h3", "s2"), ("h4", "s2"), ("s1", "s3"), ("s2", "s3"), ("s3", "h5")],
        src_hosts=["h1", "h2"],
        dst_hosts=["h5"],
    )

    topo = topohelper.build()
    topo.draw_topo(ports=True)
    switches = [switch for switch in topo.switches.values()]
    hosts = [host for host in topo.hosts.values()]

    pkt_size_dist = lambda: random.randint(64, 1514)  # 64-1514 bytes
    interval_dist = lambda: 1e-3  # 1 ms
    flowhelper = FlowHelper(env, topo, pkt_size_dist, interval_dist)  # max_packets=None -> generate packets forever
    flows = flowhelper.create_flows(4)

    for host in hosts:
        for flow in flows.values():
            host.add_receiver(FlowReceiver(env, host))

    SIM_TIME_SECONDS = 1

    # stop flows after 50% of simulation time
    # allows in-flight packets to be received
    for flow in flows.values():
        flow.stop_time = 0.5 * SIM_TIME_SECONDS

    logger.info(f"{env.now}: Starting simulation")
    env.run(until=cfg.SIM_TIME_SECONDS)
    logger.info(f"{env.now}: Simulation complete")

    print("\n=== FLOW STATISTICS ===")
    flow_stats = {}
    for flow in flows.values():
        flow_stats[flow.name] = flow.get_stats()
    print(fmt.format_flow_stats(flow_stats))

    print("\n=== RECEIVER STATISTICS ===")
    receiver_stats = {}
    for host in hosts:
        for receiver in host.receivers:
            for flow_receiver in receiver.receivers.values():
                stats = flow_receiver.get_stats()
                if stats and stats["rx_packets"] > 0:
                    receiver_stats[flow_receiver.name] = stats
    print(fmt.format_flow_receiver_stats(receiver_stats))

    print("\n=== SWITCH STATISTICS ===")
    switch_stats = {}
    for switch in switches:
        stats = switch.get_stats()
        if stats and stats["rx_packets"] > 0:
            switch_stats[switch.name] = stats
    print(fmt.format_switch_stats(switch_stats))