import logging
import random

import simpy

from simulator.core.flow import Flow
from simulator.telemetry.headers import SlicescopeShimHeader, SlicescopeHopHeader, SlicescopeHopStack, SlicescopePathHeader
from simulator.core.link import LinkHelper
from simulator.core.node import Host
from simulator.core.packet import Packet
from simulator.core.slice import SliceHelper
from simulator.core.topo import TopoHelper

logger = logging.getLogger("intsim." + __name__)


class KeyGenerationStrategy:
    def generate_key(self, packet: Packet, **kwargs) -> str:
        raise NotImplementedError("Subclasses should implement this method")


class SimpleKeyGenerationStrategy(KeyGenerationStrategy):
    def generate_key(self, packet: Packet, **kwargs) -> str:
        return packet.flow.get_flowkey()


class ComplexKeyGenerationStrategy(KeyGenerationStrategy):
    def generate_key(self, packet: Packet, **kwargs) -> str:
        flow_key = packet.flow.get_flowkey()
        egress_port = kwargs.get("egress_port", "")

        # Compute the path from per-hop headers
        path = []
        per_hop_stack = packet.headers.get("SlicescopeHopStack")
        if per_hop_stack:
            path = [hop.node for hop in per_hop_stack.stack]

        if "." in egress_port:
            _, port = egress_port.split(".", 1)

        path_str = "".join(path)
        return f"{flow_key}-{path_str}-{port}"
    


class SliceScopeKeyGenerationStrategy(KeyGenerationStrategy):
    # def generate_key(self, packet: Packet, **kwargs) -> str:
    #     slice_name = packet.tags.get("slice")
    #     egress_port = kwargs.get("egress_port", "")

    #     path = []
    #     per_hop_stack = packet.headers.get("SlicescopeHopStack")
    #     if per_hop_stack:
    #         path = [hop.node for hop in per_hop_stack.stack]

    #     if "." in egress_port:
    #         _, port = egress_port.split(".", 1)

    #     path_str = "".join(path)
    #     return f"{slice_name}-{path_str}-{port}"

    def generate_key(self, packet: Packet, **kwargs) -> str:
        slice_name = packet.tags.get("slice")
        egress_port = kwargs.get("egress_port", "")

        path = []
        per_hop_stack = packet.headers.get("SlicescopeHopStack")
        if per_hop_stack:
            path = [hop.node for hop in per_hop_stack.stack]

        if "." in egress_port:
            _, port = egress_port.split(".", 1)

        path_str = "".join(path)
        return f"{slice_name}"  # hack for now to get table miss working


if __name__ == "__main__":

    env = simpy.Environment()
    h1 = Host("h1", env)
    h2 = Host("h2", env)
    f1 = Flow(env, h1, h2, lambda: 1000, lambda: 0.1)
    print("Generating some packets...")
    packet = Packet(1, f1, h1, h2, 1000)

    shim_header = SlicescopeShimHeader()
    shim_header.set_bit(3)  # Set the 4th bit

    per_hop_stack = SlicescopeHopStack()
    hop_header = SlicescopeHopHeader()
    hop_header.node = "s1"
    hop_header.high_delay = 1
    per_hop_stack.stack.append(hop_header)
    hop_header = SlicescopeHopHeader()
    hop_header.node = "s2"
    per_hop_stack.stack.append(hop_header)
    path_header = SlicescopePathHeader()
    path_header.set_field("flow_size", 100)
    path_header.set_field("latency", 10)

    packet.add_header(shim_header)
    packet.add_header(per_hop_stack)
    packet.add_header(path_header)

    packet.show()

    # Compute simple key
    simple_strategy = SimpleKeyGenerationStrategy()
    simple_key = simple_strategy.generate_key(packet)
    print(f"Simple Key: {simple_key}")

    # Compute complex key with a specified egress port
    egress_port = "s1.p1"
    complex_strategy = ComplexKeyGenerationStrategy()
    complex_key = complex_strategy.generate_key(packet, egress_port=egress_port)
    print(f"Complex Key: {complex_key}")

    print("\nGenerating some slice traffic...")
    # define the link characteristics
    delay_dist = lambda: random.uniform(0.5e-6, 50e-6)  # 0.5-50 us propagation delay
    loss_dist = lambda: random.uniform(0, 0.1)  # 0-10% loss rate
    bandwidth = 1e9  # 1 Gbps link bandwidth
    link_helper = LinkHelper(env, delay_dist, loss_dist, bandwidth)

    # define the topology
    topohelper = TopoHelper(
        env,
        link_helper,
        switches=["s1", "s2"],
        hosts=["h1", "h2"],
        links=[("s1", "s2"), ("s1", "h1"), ("s2", "h2")],
        src_hosts=["h1"],  # traffic sources
        dst_hosts=["h2"],  # traffic destinations
    )

    topo = topohelper.build()
    slice_helper = SliceHelper(env, topo)
    slices = slice_helper.create_slices(
        num_slices=2, num_flows_per_slice=lambda: random.randint(1, 3), max_packets_per_flow=1
    )

    slice_packets = []
    for slice in slices.values():
        for flow in slice.flows:
            packets = flow.simulate_packet_generation(num_packets=2)
            for packet in packets:
                per_hop_stack = SlicescopeHopStack()
                num_hops = random.randint(1, 4)
                for _ in range(num_hops):
                    hop_header = SlicescopeHopHeader()
                    hop_header.node = random.choice(["s1", "s2", "s3", "s4", "s5"])
                    per_hop_stack.stack.append(hop_header)
                packet.add_header(per_hop_stack)
                packet.show()
                slice_packets.append(packet)

    slice_key_strategy = SliceScopeKeyGenerationStrategy()
    for packet in slice_packets:
        key = slice_key_strategy.generate_key(packet, egress_port="s1.p1")
        print(f"{packet}: Key={key}")
