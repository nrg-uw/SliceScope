from abc import ABC, abstractmethod


class RoutingStrategy(ABC):
    """
    Abstract base class for routing strategies.
    Defines the interface that all routing strategies must implement.
    """

    @abstractmethod
    def route(self, packet, next_hops):
        """
        Determines the next hop for a packet from a list of potential next hops.
        Args:
            packet (Packet): the packet to route
            next_hops (list): a list of possible next hops, determined by network topology and routing algorithm
        Returns:
            next_hop (Node): the next hop for the packet
            strategy (str): the routing strategy used
        """
        raise NotImplementedError


import random


class DeterministicECMPRoutingStrategy(RoutingStrategy):
    """
    Implements a deterministic Equal-Cost Multi-Path (ECMP) routing strategy.
    The next hop is selected in a round-robin fashion based on the packet's ID.

    Example:
    Let's say there are 3 possible next hops: [s1, s2, s3]
    For packet 1, the next hop will be s1
    For packet 2, the next hop will be s2
    For packet 3, the next hop will be s3
    For packet 4, the next hop will be s1 and so on.
    """

    def route(self, packet, next_hops):
        next_hop = next_hops[packet.id % len(next_hops)]
        return next_hop, self.__class__.__name__


class RandomECMPRoutingStrategy(RoutingStrategy):
    """
    Implements a random Equal-Cost Multi-Path (ECMP) routing strategy.
    The next hop is randomly selected from the list of potential next hops.

    Example:
    Let's say there are 3 possible next hops: [s1, s2, s3]
    For each packet, the next hop will be randomly selected from the list.
    """

    def route(self, packet, next_hops):
        next_hop = random.choice(next_hops)
        return next_hop, self.__class__.__name__


class FirstHopRoutingStrategy(RoutingStrategy):
    """
    Implements a simple routing strategy that always selects the first option when multiple next hops are available.
    Useful when no load balancing is needed or for simple topologies.

    Example:
    Let's say there are 3 possible next hops: [s1, s2, s3]
    The first hop will always be s1.
    """

    def route(self, packet, next_hops):
        next_hop = next_hops[0]
        return next_hop, self.__class__.__name__
