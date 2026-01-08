"""
Implement a link with delay and loss rate.
"""

import random
import simpy
import logging

from .node import Node
from .port import Port
import simulator.config as cfg
import simulator.utils.format_utils as fmt

logger = logging.getLogger("intsim." + __name__)


class Link:
    """
    An uni-directional link between two ports with propagation delay, loss rate, and bandwidth.
    """

    def __init__(
        self,
        env: simpy.Environment,
        port1: Port,
        port2: Port,
        delay: float,
        loss: float,
        bandwidth: float,
    ):
        """
        Create a link between two ports.
        Args:
            env (simpy.Environment): the simulation environment
            port1 (Port): the first port
            port2 (Port): the second port
            delay (float): the propagation delay in seconds
            loss (float): the loss rate between 0 and 1
            bandwidth (float): the bandwidth in bits per second
        """
        self.env = env
        self.store = simpy.Store(env)
        self.port1 = port1
        self.port2 = port2

        # in seconds; set propagation delay when the link is created
        # propagation delay should be same for all packets in the link
        self.delay = delay
        self.loss_rate = loss  # set loss rate when the link is created
        self.bandwidth = bandwidth  # in bits per second
        self.env.process(self.run())
        self.rng = random.Random(cfg.RANDOM_SEED)

    def put(self, packet):
        """Send a packet to the link"""
        self.store.put(packet)

    def get(self):
        """Receive a packet from the link store"""
        return self.store.get()

    def run(self):
        """Generator function for the link"""
        while True:
            packet = yield self.get()
            if cfg.DEBUG: logger.debug(f"{self} received {packet} at {self.env.now}")
            self.env.process(self.transmit(packet))

    def transmit(self, packet):
        """Transmit a packet through the link"""
        yield self.env.timeout(self.delay)  # simulate propagation delay
        if cfg.DEBUG: logger.debug(f"{self} {packet} propagation delay: {fmt.format_seconds(self.delay)}")

        # Simulate packet loss
        if not (self.port1.node.name.startswith("h") or self.port2.node.name.startswith("h")):
            if self.rng.random() < self.loss_rate:
                if cfg.DEBUG: logger.debug(f"{self} dropped {packet} due to link loss")
                return

        self.port2.node.put(packet)
        if cfg.DEBUG: logger.debug(f"{self} transmitted {packet} at {self.env.now}")

    def __repr__(self) -> str:
        return f"{self.port1}<->{self.port2}"


class LinkHelper:
    """
    Helper class to add links between two nodes.
    Helps adding bidirectional links.
    """

    def __init__(self, env, delay_dist, loss_dist, bandwidth):
        self.env = env
        self.delay_dist = delay_dist
        self.loss_dist = loss_dist
        self.bandwidth = bandwidth

    def install(self, node1: Node, node2: Node, delay=None, loss=None, bandwidth=None) -> tuple:
        """
        Install a link between two nodes.
        Returns a tuple of unidirectional links.
        Args:
            node1 (Node): the first node
            node2 (Node): the second node
            delay (float): the propagation delay in seconds
            loss (float): the loss rate between 0 and 1
            bandwidth (float): the bandwidth in bits per second
        """
        port1 = node1.add_port()
        port2 = node2.add_port()

        # set delay, loss, and bandwidth if not provided
        delay = delay if delay is not None else self.delay_dist()
        loss = loss if loss is not None else self.loss_dist()
        bandwidth = bandwidth if bandwidth is not None else self.bandwidth

        link1 = Link(self.env, port1, port2, delay, loss, bandwidth)
        link2 = Link(self.env, port2, port1, delay, loss, bandwidth)  # reverse link
        port1.set_link(link1)
        port2.set_link(link2)
        return (link1, link2)
