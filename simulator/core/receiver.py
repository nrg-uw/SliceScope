from abc import ABC, abstractmethod
import numpy as np
import simpy
import logging
import simulator.config as cfg

logger = logging.getLogger("intsim." + __name__)


class BaseReceiver(ABC):
    def __init__(self, env, name, component_name="RECEIVER"):
        self.env = env
        self.store = simpy.Store(env)
        self.name = name
        self.env.process(self.receive())

    def __repr__(self):
        return f"{self.name}"

    def put(self, packet):
        """Put a packet into the receiver's store"""
        self.store.put(packet)

    def get(self):
        """Get a packet from the receiver's store"""
        return self.store.get()

    def receive(self):
        """Process to receive packets and log the reception"""
        while True:
            packet = yield self.get()
            if cfg.DEBUG:
                logger.debug(f"{self} received {packet}")

    @abstractmethod
    def get_stats(self):
        """Print stats about the received packets"""
        pass


class HostReceiver(BaseReceiver):
    def __init__(self, env, host):
        super().__init__(env, f"{host.name}")
        self.host = host
        self.received_bytes = 0
        self.received_packets = 0

    def receive(self):
        """Process to receive host packets and log the reception"""
        while True:
            packet = yield self.get()
            if cfg.DEBUG:
                logger.debug(f"{self} received {packet}")
            self.received_bytes += packet.original_size
            self.received_packets += 1

    def get_stats(self, verbose=False):
        """Print stats about the received host packets"""
        stats = {
            "rx_packets": self.received_packets,
            "rx_bytes": self.received_bytes,
        }
        return stats


class FlowReceiver(BaseReceiver):
    def __init__(self, env, host):
        super().__init__(env, f"{host.name}")
        self.host = host
        self.received_bytes = 0
        self.received_packets = 0
        self.receivers: dict[str, PerFlowReceiver] = {}

    def receive(self):
        """Process to receive host packets and log the reception"""
        while True:
            packet = yield self.get()
            flow = packet.flow
            receiver = self.receivers.get(flow.name)
            if not receiver:
                receiver = PerFlowReceiver(self.env, flow)
                self.receivers[flow.name] = receiver
            receiver.put(packet)

    def get_stats(self, verbose=False):
        """Print stats about the received flow packets"""
        for receiver in self.receivers.values():
            return receiver.get_stats()


class PerFlowReceiver(BaseReceiver):
    """Receives packets from a flow at the destination host"""

    def __init__(self, env, flow):
        super().__init__(env, f"{flow.name}")
        self.flow = flow
        self.start_time = self.env.now
        self.stop_time = None
        self.received_bytes = 0
        self.received_packets = 0
        self.packet_delays = []  # list of packet delays. packet delay = time received - time sent
        self.packet_info = {}  # store packet info with timestamp

    def receive(self):
        """Process to receive flow packets, track stats, and log the reception"""
        while True:
            packet = yield self.get()
            if cfg.DEBUG:
                logger.debug(f"{self} received {packet}")
            self.received_bytes += packet.original_size
            self.received_packets += 1

            packet_delay = self.env.now - packet.tags.get("timestamp", self.env.now)
            self.packet_delays.append(packet_delay)

            path = ",".join(packet.tags.get("traversed_nodes", []))
            self.packet_info[packet.name] = {
                "timestamp": self.env.now,
                "delay": packet_delay,
                "path": path,
            }

            self.stop_time = self.env.now

    def get_stats(self):
        """Get stats about the received flow packets"""
        stats = {}
        loss_bytes = self.flow.generated_bytes - self.received_bytes
        stats["rx_packets"] = self.received_packets
        stats["rx_bytes"] = self.received_bytes
        stats["tx_bytes"] = self.flow.generated_bytes
        stats["loss_bytes"] = loss_bytes
        duration = self.stop_time - self.start_time if self.stop_time else -1
        stats["duration"] = duration
        stats["data_rate"] = self.received_bytes * 8 / duration if duration > 0 else 0
        stats["mean_delay"] = np.mean(self.packet_delays) if self.packet_delays else 0
        stats["max_delay"] = np.amax(self.packet_delays) if self.packet_delays else 0
        jitter = np.abs(np.diff(self.packet_delays)) if len(self.packet_delays) > 1 else None
        stats["mean_jitter"] = np.mean(jitter) if jitter is not None else 0
        stats["max_jitter"] = np.amax(jitter) if jitter is not None else 0
        generated_packets = self.flow.generated_packets
        packets_lost = generated_packets - self.received_packets
        stats["packet_loss_rate"] = (packets_lost / generated_packets) if generated_packets > 0 else 0

        return stats

    def get_paths(self):
        """Print the paths taken by each packet, sorted by timestamp"""
        paths = []
        if self.packet_info:
            sorted_packets = sorted(self.packet_info.items(), key=lambda item: item[1]["timestamp"])  # Sort by time
            for packet_name, info in sorted_packets:
                path = info["path"]
                paths.append((packet_name, path))
        return paths


class SliceReceiver(BaseReceiver):
    def __init__(self, env, host, slices):
        super().__init__(env, f"{host.name}")
        self.host = host
        self.received_bytes = 0
        self.received_packets = 0
        self.receivers: dict[str, PerSliceReceiver] = {}
        self.slices = slices

    def receive(self):
        """Process to receive host packets and log the reception"""
        while True:
            packet = yield self.get()
            flow = packet.flow
            slice_name = flow.tags.get("slice")
            slice = self.slices.get(slice_name)
            receiver = self.receivers.get(slice_name)
            if not receiver:
                receiver = PerSliceReceiver(self.env, slice)
                self.receivers[slice_name] = receiver
            receiver.put(packet)

    def get_stats(self, verbose=False):
        """Print stats about the received flow packets"""
        for receiver in self.receivers.values():
            return receiver.get_stats()
        
class RunningStats:
    def __init__(self):
        self.total = 0.0  # Running total
        self.count = 0    # Number of samples
        self.min_value = None
        self.max_value = None

    def update(self, value):
        """Update the running stats with a new value."""
        self.count += 1
        self.total += value
        # Update min and max
        if self.min_value is None or value < self.min_value:
            self.min_value = value
        if self.max_value is None or value > self.max_value:
            self.max_value = value


class PerSliceReceiver(BaseReceiver):
    """Receives packets from a slice at the destination host"""

    def __init__(self, env, slice):
        super().__init__(env, f"{slice.name}")
        self.slice = slice
        self.slice_name = slice.name
        self.flows = {}  # flow_name: flow
        self.start_time = self.env.now
        self.stop_time = None
        self.received_bytes = 0
        self.received_packets = 0
        self.packet_delay = RunningStats() # packet delay = time received - time sent
        self.packet_info = {}  # store packet info with timestamp

    def receive(self):
        """Process to receive flow packets, track stats, and log the reception"""
        while True:
            packet = yield self.get()
            if cfg.DEBUG:
                logger.debug(f"{self} received {packet}")
            self.received_bytes += packet.original_size
            self.received_packets += 1
            flow = packet.flow
            self.flows[flow.name] = flow

            packet_delay = self.env.now - packet.tags.get("timestamp", self.env.now)
            self.packet_delay.update(packet_delay)

            path = ",".join(packet.tags.get("traversed_nodes", []))
            self.packet_info[packet.name] = {
                "timestamp": self.env.now,
                "delay": packet_delay,
                "path": path,
            }

            self.stop_time = self.env.now

    def get_stats(self):
        """Get stats about the received flow packets"""
        stats = {}
        packet_size_bytes = self.received_bytes / self.received_packets if self.received_packets > 0 else 0
        generated_bytes = sum(flow.generated_bytes for flow in self.flows.values())
        loss_percent = (generated_bytes - self.received_bytes) / generated_bytes * 100 if generated_bytes > 0 else 0
        duration = self.stop_time - self.start_time if self.stop_time else -1
        data_rate_mbps = (self.received_bytes * 8 / duration) / 1e6 if duration > 0 else 0
        max_delay_ms = self.packet_delay.max_value * 1e3
        
        stats["type"] = self.slice.type
        stats["pkt_size_bytes"] = packet_size_bytes
        stats["duration_seconds"] = duration
        stats["data_rate_mbps"] = data_rate_mbps
        stats["rx_packets"] = self.received_packets
        stats["rx_bytes"] = self.received_bytes
        stats["loss_percent"] = loss_percent
        stats["max_delay_ms"] = max_delay_ms
        return stats
