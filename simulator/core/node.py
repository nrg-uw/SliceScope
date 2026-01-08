import logging
from abc import ABC, abstractmethod

import networkx as nx
import simpy

import simulator.config as cfg
from .port import Port
from .routing import RoutingStrategy

logger = logging.getLogger("intsim." + __name__)

class Node(ABC):
    def __init__(self, name, env):
        self.name = name
        self.env = env
        self.store = simpy.Store(env)
        self.next_hop = {}  # {dst: next_hop}
        self.ports = {}  # store ports and corresponding links
        self.port_counter = 1  # counter for port names
        self.bytes_received = 0
        self.bytes_transmitted = 0

    def __repr__(self):
        return f"{self.name}"

    def put(self, packet):
        self.store.put(packet)

    def get(self):
        return self.store.get()

    @abstractmethod
    def receive(self):
        """Receive a packet"""
        pass

    @abstractmethod
    def send(self, packet, port_number):
        """
        Send a packet out of a port.
        We consider output queued nodes, so the packet is enqueued in the port.
        """
        pass

    def compute_next_hop(self, topo):
        """
        Computes the next hops (for different possible shortest paths)
        for each destination node in the topology.
        """
        for node_name in topo.G.nodes():
            if topo.G.nodes[node_name]["type"] == "host":

                paths = nx.all_shortest_paths(topo.G, self.name, node_name, weight="weight")
                next_hops = []
                for shortest_path in paths:
                    if len(shortest_path) > 1:
                        next_hop = topo.G.nodes[shortest_path[1]]["data"]
                        next_hops.append(next_hop)

                self.next_hop[node_name] = next_hops

    def add_topology_graph(self, G):
        self.G = G

    def add_port(self):
        """
        Add a port to the node.
        Port number is automatically assigned, starting from 0.
        """
        port_number = self.port_counter
        self.port_counter += 1
        port = Port(self.env, self, port_number)
        self.ports[port.name] = port
        return port


class Switch(Node):
    def __init__(self, name, env, routing_strategy):
        super().__init__(name, env)
        self.connected_hosts = []
        self.packets_processed = 0
        self.switch_number = int(name[1:])
        self.env.process(self.receive())
        self.packets_received = 0
        self.packets_dropped = 0
        self.egress_processors: list = []
        self.ingress_processors: list = []
        self.routing_strategy: RoutingStrategy = routing_strategy

    def add_ingress_processor(self, processor):
        self.ingress_processors.append(processor)

    def add_egress_processor(self, processor):
        self.egress_processors.append(processor)

    def receive(self):
        while True:
            packet = yield self.get()
            self.packets_received += 1
            self.bytes_received += packet.size
            ingress_port = self.get_ingress_port(packet)
            ingress_timestamp = self.env.now
            if cfg.DEBUG: logger.debug(f"{self} received {packet} from {packet.last_hop} on {ingress_port}")
            next_hop_info = self.route_packet(packet)

            if not next_hop_info:
                self.packets_dropped += 1
                if cfg.DEBUG: logger.error(f"{self} dropped {packet} because no next hop found")
                continue

            packet.last_hop = self
            egress_port = next_hop_info["out_port"]

            for processor in self.ingress_processors:
                processor.process(
                    packet,
                    ingress_port=ingress_port,
                    ingress_timestamp=ingress_timestamp,
                    egress_port=egress_port,
                )

            self.send(packet, egress_port)

    def send(self, packet, port_number):
        if port_number in self.ports:
            packet.last_hop = self
            port = self.ports[port_number]
            if cfg.DEBUG: logger.debug(f"{self} sent {packet} to {port}")
            port.enqueue(packet)
        else:
            if cfg.DEBUG: logger.error(f"{self} does not have port {port_number}")

    def get_ingress_port(self, packet):
        """
        Determines the ingress port for the received packet.
        """
        last_hop = packet.last_hop
        ports = self.G.get_edge_data(last_hop.name, self.name)["ports"]
        return ports[self.name]

    def route_packet(self, packet):
        """
        Determines the next hop for the packet based on the routing strategy.
        """
        next_hops = self.next_hop.get(packet.dst.name, [])
        if not next_hops:
            if cfg.DEBUG: logger.error(f"No next hops for destination {packet.dst.name}")
            return

        next_hop, method = self.routing_strategy.route(packet, next_hops)

        if cfg.DEBUG: logger.debug(f"{self} using {method}, {packet} next hop {next_hop.name}")

        ports = self.G.get_edge_data(self.name, next_hop.name)["ports"]
        out_port = ports[self.name]

        return {"next_hop": next_hop, "out_port": out_port}

    def add_connected_host(self, host):
        self.connected_hosts.append(host)

    def get_stats(self):
        rx_packets = self.packets_received
        drop_packets = self.packets_dropped
        tx_packets = rx_packets - drop_packets
        rx_bytes = self.bytes_received
        tx_bytes = self.bytes_transmitted

        stats = {
            "rx_packets": rx_packets,
            "drop_packets": drop_packets,
            "tx_packets": tx_packets,
            "rx_bytes": rx_bytes,
            "tx_bytes": tx_bytes,
        }

        return stats


class Host(Node):
    def __init__(self, name, env):
        super().__init__(name, env)
        self.connected_switch = None
        self.app = None
        self.env.process(self.receive())
        self.receivers: list = []  # list of receivers

    def set_connected_switch(self, switch):
        self.connected_switch = switch

    def add_port(self):
        if self.ports:
            logger.error(f"{self} already has a port")
            return
        return super().add_port()

    def get_port(self):
        """Get the single port of the host"""
        if not self.ports:
            logger.error(f"{self} does not have any ports")
            return None

        # return the first port
        return next(iter(self.ports.values()))

    def send(self, packet, port):
        """Send a packet from the host"""

        # if packet reached destination, then return
        # else, send packet to connected switch
        if packet.dst.name == self.name:
            if cfg.DEBUG: logger.debug(f"{packet} reached destination {self}")
            self.send_to_receiver(packet)
            return

        if port.name in self.ports:
            packet.last_hop = self
            if cfg.DEBUG: logger.debug(f"{self} sent {packet} ({packet.size} bytes) to {port}")
            port.enqueue(packet)
        else:
            logger.error(f"{self} does not have port {port}")

    def receive(self):
        while True:
            packet = yield self.get()

            # came from switch
            if packet.last_hop:
                last_hop = packet.last_hop
                ports = self.G.get_edge_data(last_hop.name, self.name)["ports"]
                in_port = ports[self.name]
                if cfg.DEBUG: logger.debug(f"{self} received {packet} from {last_hop} on port {in_port}")
            else:
                if cfg.DEBUG: logger.debug(f"{self} received {packet} from {packet.flow}")

            port = self.get_port()
            self.send(packet, port)

    def send_to_receiver(self, packet):
        """Send packet to all connected receivers"""
        for receiver in self.receivers:
            receiver.put(packet)

    def add_receiver(self, receiver):
        self.receivers.append(receiver)

