import random
import simpy
import logging

from .packet import Packet
from .node import Host
import simulator.config as cfg

logger = logging.getLogger("intsim." + __name__)


class Flow:
    flow_id = 1

    def __init__(
        self,
        env,
        src,
        dst,
        pkt_size_dist,
        interval_dist,
        burst_size_dist,
        burst_interval_dist=None,
        max_packets=None,
        start_time=0,
        stop_time=None,
        slice=None,
    ):
        """
        Flow class represents a flow of packets from a source host to a destination host.
        Args:
            env (simpy.Environment): the simulation environment
            src (Host): the source host
            dst (Host): the destination host
            pkt_size_dist (function): a function that returns the size of the next packet
            interval_dist (function): a function that returns the time until the next packet
            max_packets (int): the maximum number of packets to generate
            start_time (int): the time at which the flow starts generating packets
            stop_time (int): the time at which the flow stops generating packets
        """
        self.env = env
        self.id = Flow.flow_id
        self.name = f"f{Flow.flow_id}"
        Flow.flow_id += 1
        if not isinstance(src, Host) or not isinstance(dst, Host):
            raise TypeError("src and dst must be of type Host")
        self.src = src
        self.dst = dst
        self.pkt_size_dist = pkt_size_dist
        self.interval_dist = interval_dist
        self.burst_size_dist = burst_size_dist
        self.burst_interval_dist = (
            burst_interval_dist
            if burst_interval_dist
            else lambda: random.expovariate(1 / 0.1)
        )
        self.max_packets = max_packets
        self.start_time = start_time
        self.stop_time = stop_time
        self.slice = slice
        self.tags = {}
        self.generated_packets = 0
        self.generated_bytes = 0
        self.stop_time_actual = None
        self.load = 0  # load in bps
        self.load_track_interval = 1e-3  # 1 ms
        self.load_last_tracked_time = 0
        self.load_last_tracked_bytes = 0
        self.load_max = 0
        self.env.process(self.generate_packets_v2())

    def __repr__(self):
        return f"{self.name}"

    def get_flowkey(self):
        return self.name

    def is_active(self):
        """Check if the flow is active"""
        return (
            self.start_time <= self.env.now < self.stop_time if self.stop_time else True
        )

    def get_stats(self):
        """Get stats about the flow."""

        if self.stop_time_actual is None:
            return {}

        duration = self.stop_time_actual - self.start_time
        data_rate = self.generated_bytes * 8 / duration if duration > 0 else 0

        stats = {
            "duration": duration,
            "data_rate": data_rate,
            "tx_packets": self.generated_packets,
            "tx_bytes": self.generated_bytes,
            "max_load": self.load_max,
        }

        return stats

    def generate_packets_v2(self):
        yield self.env.timeout(self.start_time)
        logger.info(f"{self.name} started generating packets (v2) at {self.start_time}")
        self.load_last_tracked_time = self.env.now

        while self.max_packets is None or self.generated_packets < self.max_packets:
            interval = self.interval_dist()
            pkt_size = self.pkt_size_dist()

            if self.stop_time is not None and self.env.now + interval > self.stop_time:
                break

            self.generated_packets += 1
            self.generated_bytes += pkt_size
            packet = Packet(
                id=self.generated_packets,
                flow=self,
                src=self.src,
                dst=self.dst,
                size=pkt_size,
            )
            packet.tags["timestamp"] = self.env.now
            self.add_packet_tags(packet)
            if cfg.DEBUG:
                logger.debug(f"{self.name} generated packet {packet} at {self.env.now}")
            self.src.put(packet)

            self.stop_time_actual = self.env.now
            self.track_load()
            self.update_slice_stats(packet)

            yield self.env.timeout(interval)

        logger.info(f"{self.name} stopped generating packets (v2) at {self.env.now}")

    def generate_packets(self):

        # Wait until the start time
        yield self.env.timeout(self.start_time)

        logger.info(f"{self.name} started generating packets at {self.start_time}")
        self.load_last_tracked_time = self.env.now

        # for a flow, pkt_size is fixed for all packets
        # this is typically the case for streaming applications, FTP etc.
        # packet sizes may vary for other applications such as online gaming or adaptive streaming.
        # pkt_size = self.pkt_size_dist()

        while self.max_packets is None or self.generated_packets < self.max_packets:

            # burst handling
            burst_size = self.burst_size_dist()  # burst size varies for each burst
            pkt_size = self.pkt_size_dist()  # pkt_size varies for each burst
            interval = (
                self.interval_dist()
            )  # per packet interval, varies for each burst

            for _ in range(burst_size):

                # Check if the current time is beyond the stop time
                if (
                    self.stop_time is not None
                    and self.env.now + interval > self.stop_time
                ):
                    break

                # Create and send the packet
                self.generated_packets += 1
                self.generated_bytes += pkt_size
                packet = Packet(
                    id=self.generated_packets,
                    flow=self,
                    src=self.src,
                    dst=self.dst,
                    size=pkt_size,
                )
                packet.tags["timestamp"] = self.env.now
                self.add_packet_tags(packet)
                if cfg.DEBUG:
                    logger.debug(
                        f"{self.name} generated packet {packet} at {self.env.now}"
                    )
                self.src.put(packet)

                self.stop_time_actual = self.env.now
                self.track_load()
                self.update_slice_stats(packet)

                # Wait between packets in the burst
                yield self.env.timeout(interval)

            # Wait between bursts
            yield self.env.timeout(self.burst_interval_dist())

        logger.info(f"{self.name} stopped generating packets at {self.stop_time}")

    def update_slice_stats(self, packet):
        if self.slice is not None:
            self.slice.generated_packets_interval += 1
            self.slice.generated_bytes_interval += packet.original_size

            self.slice.generated_bytes += packet.original_size
            self.slice.generated_packets += 1
            self.slice.pkt_size = (
                self.slice.generated_bytes / self.slice.generated_packets
                if self.slice.generated_packets > 0
                else 0
            )
            if self.stop_time_actual is not None:
                if self.slice.stop_time_actual is not None:
                    self.slice.stop_time_actual = max(
                        self.slice.stop_time_actual, self.stop_time_actual
                    )
                else:
                    self.slice.stop_time_actual = self.stop_time_actual

    def track_load(self):
        if (self.env.now - self.load_last_tracked_time) >= self.load_track_interval:
            load = (
                (self.generated_bytes - self.load_last_tracked_bytes)
                * 8
                / self.load_track_interval
            )
            self.load_max = max(self.load_max, load)
            self.load = load
            self.load_last_tracked_time = self.env.now
            self.load_last_tracked_bytes = self.generated_bytes

    def add_packet_tags(self, packet):
        """Allows adding custom tags to the packet"""
        for tag, value in self.tags.items():
            packet.tags[tag] = value

    def simulate_packet_generation(self, num_packets=2):
        """
        Simulate packet generation for the flow.
        Useful for testing and debugging.
        """
        packets = []
        current_time = self.start_time

        for i in range(num_packets):
            packet_size = self.pkt_size_dist()
            interval = self.interval_dist()

            # Check if the current time is beyond the stop time
            if self.stop_time is not None and current_time + interval > self.stop_time:
                break

            # Create the packet and add it to the list
            packet = Packet(
                id=i + 1, flow=self, src=self.src, dst=self.dst, size=packet_size
            )
            packet.tags["timestamp"] = current_time
            self.add_packet_tags(packet)
            packets.append(packet)

            current_time += interval

        return packets


class FlowHelper:
    """Helps create multiple flows easily"""

    def __init__(self, env, topo, pkt_size_dist, interval_dist, max_packets=None):
        self.flows = {}
        self.env = env
        self.topo = topo
        self.pkt_size_dist = pkt_size_dist
        self.interval_dist = interval_dist
        self.max_packets = max_packets
        self.rng = random.Random(cfg.RANDOM_SEED)

    def create_flows(self, num_flows, src_host_name=None, dst_host_name=None):
        """
        Create multiple flows between source and destination hosts.
        If src_host_name and dst_host_name are not provided, they are randomly selected.
        Args:
            num_flows (int): the number of flows to create
            src_host_name (str): the name of the source host
            dst_host_name (str): the name of the destination host
        Returns:
            flows (dict): a dictionary of flows with flow keys
        """
        for i in range(num_flows):
            src_host_name = (
                src_host_name if src_host_name else self.rng.choice(self.topo.src_hosts)
            )
            dst_host_name = (
                dst_host_name if dst_host_name else self.rng.choice(self.topo.dst_hosts)
            )
            src = self.topo.hosts.get(src_host_name)
            dst = self.topo.hosts.get(dst_host_name)

            if src == dst:
                logger.error(f"Source {src} and destination hosts are the same")
                continue

            if src is None or dst is None:
                logger.error(
                    f"Source {src_host_name} or destination host {dst_host_name} not found"
                )
                continue

            flow = Flow(
                self.env,
                src,
                dst,
                self.pkt_size_dist,
                self.interval_dist,
                self.max_packets,
            )
            self.flows[flow.get_flowkey()] = flow
            if cfg.DEBUG:
                logger.debug(f"Created flow {flow} from {src} to {dst}")

        return self.flows
