from abc import ABC, abstractmethod
import logging
import simulator.config as cfg
from simulator.core.port import Port
from simulator.utils import format_utils as fmt

logger = logging.getLogger("intsim." + __name__)


class Processor(ABC):
    def __init__(self, switch):
        self.switch = switch
        self.env = switch.env

    @abstractmethod
    def process(self, packet, **kwargs):
        """
        Process the packet.
        Args:
            packet (Packet): Packet to process
            switch (Switch): Switch that is processing the packet
            **kwargs: Additional arguments representing metadata
        """
        pass


class SimpleIngressProcessor(Processor):
    """Example IngressProcessor that counts the number of packets processed"""

    def process(self, packet, **kwargs):
        self.switch.packets_processed += 1
        if cfg.DEBUG: logger.debug(f"{self.switch} processing {packet}")
        packet.show()


class TelemetryTaggerIngressProcessor(Processor):
    """
    Example IngressProcessor that adds basic telemetry information to the packet tags, such as ingress times.
    """

    def process(self, packet, **kwargs):
        packet.tags["ingress_time"] = self.env.now
        if cfg.DEBUG: logger.debug(f"{self.switch} {packet} -  adding ingress metadata")
        packet.show()


class TelemetryTaggerEgressProcessor(Processor):
    """
    Example EgressProcessor that adds basic telemetry information to the packet tags, such as egress times and traversed nodes.
    """

    def process(self, packet, **kwargs):
        packet.tags["egress_time"] = self.switch.env.now
        packet.tags.setdefault("traversed_nodes", [])
        packet.tags["traversed_nodes"].append(self.switch.name)
        if cfg.DEBUG: logger.debug(f"{self.switch} {packet} - adding egress metadata")
        packet.show()


class HopLatencyTrackerEgressProcessor(Processor):
    """
    Tracks the hop latency for each packet and constructs a time series of hop latencies.

    Hop latency includes more than just queuing delay. It accounts for the total time a packet
    spends waiting in the queue before it can be transmitted. This wait time includes:
    - The time spent waiting for any ongoing packet transmission to complete.
    - The queuing delay, which is the time taken to transmit all packets already in the queue
      before the current packet.

    Example:
    Suppose a packet arrives at a queue where:
    - Packet 1 is currently halfway through its transmission and will take an additional 4ms to complete.
    - Packet 2 is waiting in the queue and will take 3ms to transmit.
      The incoming packet will experience a wait time of 7ms (4ms + 3ms). This 7ms is the hop latency
      for that packet in our simulation, as it does not include the packet's own transmission time.

    Note:
    - The queuing delay for the incoming packet in this case will be 3ms, which is the time
      required to transmit Packet 2 before the incoming packet can start its transmission.
    - Depending on where the egress time is recorded, hop latency can also include the packet's
      own transmission time. In our simulation, hop latency does **not** include the packet's
      own transmission time; it only accounts for the time before the packet starts being transmitted.
    """

    def __init__(self, switch):
        super().__init__(switch)
        self.hop_latencies = {}

    def process(self, packet, **kwargs):
        port = kwargs["port"]
        if "ingress_time" not in packet.tags:
            raise ValueError("Missing ingress time for packet. Possibly missing TelemetryTaggerIngressProcessor?")
            return

        hop_latency = self.switch.env.now - packet.tags["ingress_time"]
        self.hop_latencies.setdefault(port.name, {})
        self.hop_latencies[port.name][self.env.now] = hop_latency
        if cfg.DEBUG: logger.debug(f"{self.switch} {packet} - hop latency: {fmt.format_seconds(hop_latency)}")


class QueueTrackerEgressProcessor(Processor):
    """
    Tracks queue size for each packet and builds a timeseries of queue stats for each port. Queue stats include queue packets, queue size, and queuing delay.
    """

    def __init__(self, switch):
        super().__init__(switch)
        self.queue_packets = {}
        self.queue_sizes = {}
        self.queuing_delays = {}

    def track_queue_stats_for_port(self, packet, port: Port):
        """
        Track queue stats at every step for the port.
        """
        priority = packet.tags.get("priority", "low")
        queue_packets = port.scheduler.get_queue_packets(priority=priority)
        queue_size = port.scheduler.get_queue_size(priority=priority)
        queue_delay = (queue_size * 8 / port.link.bandwidth) if port.link.bandwidth > 0 else float("inf")

        self.queue_packets.setdefault(port.name, [])
        self.queue_sizes.setdefault(port.name, [])
        self.queuing_delays.setdefault(port.name, [])

        self.queue_packets[port.name].append(queue_packets)
        self.queue_sizes[port.name].append(queue_size)
        self.queuing_delays[port.name].append(queue_delay)

        if cfg.DEBUG:logger.debug(f"{port} {packet} - queue size: {queue_packets} packets, "
                                  f"{fmt.format_bytes(queue_size)}, {fmt.format_seconds(queue_delay)}"
        )

    def process(self, packet, **kwargs):
        port = kwargs["port"]
        self.track_queue_stats_for_port(packet, port)
