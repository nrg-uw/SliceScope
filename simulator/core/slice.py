import logging
import random
from typing import Callable

import numpy as np

import simulator.config as cfg
from simulator.utils.slice_utils import get_slice_sla, generate_slice_profile
from .flow import Flow

logger = logging.getLogger("intsim." + __name__)


class Slice:
    slice_id = 1

    def __init__(self, env, slice_type, sla, start_time=None, stop_time=None):
        """
        Slice class represents a slice in a network.
        Args:
            slice_type (str): Type of the slice (e.g., eMBB, URLLC, mMTC)
            sla (dict): Service Level Agreement for the slice
            start_time (float): the time at which the slice starts
            stop_time (float): the time at which the slice stops
        """
        self.env = env
        self.name = f"slice{Slice.slice_id}"
        Slice.slice_id += 1
        self.type = slice_type
        self.sla = sla  # each slice has an SLA
        self.start_time = start_time if start_time else 0
        self.stop_time = stop_time
        self.stop_time_actual = None
        self.flows = []  # each slice may have one or more flows

        # stats
        self.generated_packets = 0
        self.generated_bytes = 0
        self.load_bytes = 0  # load in bps
        self.load_track_interval = 1e-3  # 1 ms
        self.load_last_tracked_time = 0
        self.load_last_tracked_bytes = 0
        self.load_max_bytes = 0
        self.pkt_size = 0

        ## more stats
        self.generated_packets_interval = 0
        self.generated_bytes_interval = 0

        self.env.process(self.run())

    def __repr__(self):
        return f"{self.name}"

    def run(self):
        while True:
            self.track_load()
            yield self.env.timeout(1e-3)

    def track_load(self):
        if (self.env.now - self.load_last_tracked_time) >= self.load_track_interval:
            load_bytes = (
                self.generated_bytes - self.load_last_tracked_bytes
            ) / self.load_track_interval
            self.load_max_bytes = max(self.load_max_bytes, load_bytes)
            self.load_bytes = load_bytes
            self.load_last_tracked_time = self.env.now
            self.load_last_tracked_bytes = self.generated_bytes

    def show(self):
        if cfg.DEBUG:
            formatted_sla = ", ".join(
                [
                    f"{k}: {v:.2f}"
                    for k, v in self.sla.items()
                    if isinstance(v, (int, float))
                ]
            )
            duration = (
                self.stop_time - self.start_time if self.stop_time else "unlimited"
            )
            logger.debug(
                f"Slice: {self.name} | Type: {self.type} | SLA: [{formatted_sla}] | "
                f"Flows: {self.flows} | Start: {self.start_time} | Stop: {self.stop_time} | Duration: {duration}"
            )

    def show_traffic_characteristics(self):
        if cfg.DEBUG:
            packet_sizes = [
                flow.pkt_size_dist() for flow in self.flows for _ in range(1000)
            ]
            packet_intervals = [
                flow.interval_dist() for flow in self.flows for _ in range(1000)
            ]

            logger.debug(
                f"Slice: {self.name} | Packet sizes - mean: {np.mean(packet_sizes):.2f}, "
                f"min: {np.min(packet_sizes)}, max: {np.max(packet_sizes)} | "
                f"Packet intervals - mean: {np.mean(packet_intervals):.2f}, "
                f"min: {np.min(packet_intervals)}, max: {np.max(packet_intervals)}"
            )

    def is_active(self):
        """Check if the slice is active at the current time"""
        return (
            self.start_time <= self.env.now < self.stop_time if self.stop_time else True
        )

    def get_stats(self):
        """Get stats about the flow."""

        duration = (
            self.stop_time_actual - self.start_time if self.stop_time_actual else 0
        )
        data_rate_mbps = (
            (self.generated_bytes * 8) / 1e6 / duration if duration > 0 else 0
        )
        max_load_mbps = (self.load_max_bytes * 8) / 1e6

        stats = {
            "type": self.type,
            "pkt_size_bytes": (
                self.generated_bytes / self.generated_packets
                if self.generated_packets > 0
                else 0
            ),
            "duration_seconds": duration,
            "data_rate_mbps": data_rate_mbps,
            "max_load_mbps": max_load_mbps,
            "tx_packets": self.generated_packets,
            "tx_bytes": self.generated_bytes,
        }

        return stats


class SliceHelper:
    """Helps create multiple slices and flows in each slice"""

    def __init__(self, env, topo, duration=None, arrival_rate=1.0, duration_mean=10.0):
        """
        SliceHelper class helps create multiple slices and flows in each slice.
        Args:
            env (simpy.Environment): the simulation environment
            topo (Topology): the network topology
            duration (float): the duration of the simulation
            arrival_rate (float): the arrival rate of slices (slices per second).
            duration_mean (float): the mean duration of a slice (seconds)
        """
        self.slices = {}
        self.env = env
        self.topo = topo
        self.slice_types = ["eMBB", "URLLC", "mMTC", "eMBB-LLC"]
        self.duration = duration
        self.arrival_rate = arrival_rate
        self.duration_mean = duration_mean
        self.rng = random.Random(cfg.RANDOM_SEED)
        self.slice_priorities = {
            "eMBB": "medium",
            "URLLC": "high",
            "mMTC": "low",
            "eMBB-LLC": "medium",
        }

    def slice_arrival_time(self):
        """
        Generate slice arrival time according to a Poisson process.
        Note: Generates inter-arrival times, not absolute times.
        """
        return self.rng.expovariate(self.arrival_rate)

    def slice_duration(self):
        """
        Generate slice duration according to an exponential distribution with a mean.
        """
        return self.rng.expovariate(1.0 / self.duration_mean)

    def calculate_max_possible_slices(self):
        """
        Calculate the maximum number of slices that can be created in the given duration.
        """
        import math

        if not self.duration:
            return float("inf")

        mean_arrival_time = 1 / self.arrival_rate
        max_possible_slices = self.duration / mean_arrival_time
        return math.floor(max_possible_slices)

    def select_slice_type(self, slice_types, slice_type_probabilities=None):
        """
        Select a slice type based on given probabilities.

        Args:
            slice_types (list): List of available slice types.
            slice_type_probabilities (dict, optional): Dictionary of probabilities for each slice type.

        Returns:
            str: Selected slice type.

        Raises:
            ValueError: If the sum of probabilities is zero or all probabilities are zero.
        """
        if slice_type_probabilities is None:
            probabilities = [1 / len(slice_types)] * len(slice_types)
        else:
            probabilities = [
                slice_type_probabilities.get(slice_type, 0.0)
                for slice_type in slice_types
            ]

        # Ensure that probabilities sum to 1
        total_probability = sum(probabilities)
        if total_probability == 0:
            raise ValueError(
                "The sum of probabilities is zero. Provide at least one non-zero probability."
            )

        probabilities = [prob / total_probability for prob in probabilities]

        return self.rng.choices(slice_types, weights=probabilities)[0]

    def create_slices(
        self,
        num_slices: int,
        num_flows_per_slice: Callable[..., int],
        max_packets_per_flow=None,
        slice_type_probabilities=None,
    ):
        """
        Create multiple slices with one or more flows in each slice.
        Args:
            num_slices (int): Number of slices to create
            num_flows_per_slice (Callable[..., intpath]): Function that returns number of flows per slice
            max_packets_per_flow (int): Maximum number of packets in a flow. Default is None (unlimited).
            slice_type_probabilities (dict): Probabilities of each slice type. Default is None (equal probabilities).
        """

        max_possible_slices = self.calculate_max_possible_slices()
        if num_slices > max_possible_slices:
            raise ValueError(
                f"Cannot create {num_slices} slices in {self.duration} seconds with arrival rate {self.arrival_rate}. "
                f"Maximum possible slices: {max_possible_slices}"
            )

        for slice_index in range(num_slices):

            slice_type = self.select_slice_type(
                self.slice_types, slice_type_probabilities
            )
            sla = get_slice_sla(slice_type)

            if cfg.SLICE_DURATION_CONTINUOUS:
                start_time = 0
                stop_time = cfg.SIM_TIME_SECONDS
            else:
                arrival_times = [
                    self.slice_arrival_time() for _ in range(slice_index + 1)
                ]
                start_time = sum(arrival_times) if self.duration else None
                stop_time = (
                    start_time + self.slice_duration()
                    if start_time and self.duration
                    else None
                )

            slice = Slice(self.env, slice_type, sla, start_time, stop_time)
            self.slices[slice.name] = slice
            num_flows = num_flows_per_slice()
            self.create_flows(slice, num_flows, max_packets_per_flow)

        return self.slices

    def create_flows(self, slice, num_flows, max_packets):
        """Create flows in a slice.
        Args:
            slice (Slice): Slice object
            num_flows (int): Number of flows to create
            max_packets (int): Maximum number of packets in a flow
        """
        for _ in range(num_flows):
            flow_characteristics = generate_slice_profile(
                self.env, slice.slice_id, slice.type
            )
            packet_size_dist = flow_characteristics["pkt_size_dist"]
            interval_dist = flow_characteristics["interval_dist"]
            burst_size_dist = flow_characteristics["burst_size_dist"]
            burst_interval_dist = flow_characteristics["burst_interval_dist"]

            src_host_name = self.rng.choice(self.topo.src_hosts)
            dst_host_name = self.rng.choice(self.topo.dst_hosts)
            src = self.topo.hosts[src_host_name]
            dst = self.topo.hosts[dst_host_name]

            start_time = slice.start_time
            stop_time = slice.stop_time

            flow = Flow(
                self.env,
                src,
                dst,
                packet_size_dist,
                interval_dist,
                burst_size_dist,
                burst_interval_dist,
                max_packets,
                start_time,
                stop_time,
                slice=slice,
            )
            flow.tags["slice"] = slice.name  # add slice name as a tag to the flow
            flow.tags["slice_type"] = slice.type  # add slice type as a tag to the flow
            flow.tags["priority"] = self.slice_priorities[slice.type]
            slice.flows.append(flow)
