import logging
from collections import defaultdict

import numpy as np
import pandas as pd
from natsort import natsorted
import simulator.config as cfg

from simulator.core.receiver import BaseReceiver

logger = logging.getLogger("intsim." + __package__)


class VanillaINTPacketProcessor:
    def __init__(self, env, name, key_type, slices):
        self.env = env
        self.name = name
        self.key_type = key_type
        self.slices = slices
        self.telemetry_data = defaultdict(list)
        self.hop_telemetry_data = defaultdict(lambda: defaultdict(list))  # slice -> hop -> report
        self.rx_packets = defaultdict(int)
        self.rx_bytes = defaultdict(float)
        self.slice_to_flow_map = defaultdict(list)
        self.cumulative_hop_count = defaultdict(int)  # how many hops were traversed in total
        self.cumulative_overhead = defaultdict(float)  # how much total additional bits were transmitted for telemetry
        self.cumulative_bytes = defaultdict(float)  # how many bytes transmitted total including INT

    def get_key(self, packet):
        return packet.flow.name if self.key_type == "flow" else packet.flow.tags.get("slice", "default_slice")

    def process_packet(self, packet, path):
        key = self.get_key(packet)
        self.rx_packets[key] += 1
        self.rx_bytes[key] += packet.original_size

        if self.key_type == "slice":
            slice_name = packet.flow.tags.get("slice", "default_slice")
            self.slice_to_flow_map[slice_name].append(packet.flow.name)

        self.extract_hop_telemetry_from_packet(packet, key, path)

        latency, jitter, loss = self.extract_telemetry_from_packet(packet, key, path)
        latency = latency + cfg.PROPAGATION_DELAY_TN  # add simplified model of prop delay
        if loss:
            loss = loss / self.rx_bytes[key]

        if any(v is None for v in [latency, jitter, loss]):
            logger.error(f"Missing telemetry data in packet {packet}")

        self.extract_telemetry_from_tags(packet, key)

        self.telemetry_data[key].append(
            {
                "packet": packet.name,
                "timestamp": self.env.now,
                "path": path,
                "latency": latency,
                "jitter": jitter,
                "loss": loss,
            }
        )

    def extract_hop_telemetry_from_packet(self, packet, key, path):
        per_hop_stack_header = packet.headers.get("VanillaINTPerHopStack")
        if per_hop_stack_header is not None:
            per_hop_stack = per_hop_stack_header.stack

            # distribute TN delay equally?
            path_length = len(per_hop_stack)
            tn_delay_per_hop = cfg.PROPAGATION_DELAY_TN / path_length

            for hop in per_hop_stack:
                self.hop_telemetry_data[key][hop.node].append({
                    "packet": packet.name,
                    "timestamp": self.env.now,
                    "latency": hop.latency + tn_delay_per_hop
                }    
            )


    def extract_telemetry_from_packet(self, packet, key, path):
        per_hop_stack_header = packet.headers.get("VanillaINTPerHopStack")
        if per_hop_stack_header is not None:
            per_hop_stack = per_hop_stack_header.stack
            latency = self.compute_pathwise_latency(per_hop_stack, path)
            loss = self.compute_pathwise_loss(per_hop_stack, path)
            jitter = self.compute_pathwise_jitter(per_hop_stack, path)
            return latency, jitter, loss
        else:
            logger.warning(f"Packet {packet} does not have a VanillaINTPerHopStack header")
            return None, None, None

    def compute_pathwise_latency(self, per_hop_stack, path):
        pathwise_latency = sum(hop.latency for hop in per_hop_stack)
        return pathwise_latency

    def compute_pathwise_loss(self, per_hop_stack, path):
        pathwise_loss = sum(hop.loss for hop in per_hop_stack)
        return pathwise_loss

    def compute_pathwise_jitter(self, per_hop_stack, path):
        pathwise_jitter = abs(sum(hop.jitter for hop in per_hop_stack))
        return pathwise_jitter

    def extract_telemetry_from_tags(self, packet, key):
        self.cumulative_hop_count[key] += packet.tags.get("hop_count", 0)
        self.cumulative_overhead[key] += packet.tags.get("cumulative_overhead", 0)  # for a slice
        self.cumulative_bytes[key] += packet.tags.get("cumulative_bytes", 0)

    def create_timeline(self, metric):
        timeline = {}
        for key, entry in self.telemetry_data.items():
            timeline[key] = [(d["timestamp"], d[metric]) for d in entry]
        return timeline

    def get_timeline_stats(self):
        timeline_stats = {}
        metrics = ["latency", "loss", "jitter"]

        for key in self.telemetry_data:
            timeline_stats[key] = {}
            for metric in metrics:
                metric_timeline = self.create_timeline(metric)
                metric_values = [d[1] for d in metric_timeline[key]]
                numeric_values = [v for v in metric_values if v is not None]  # Filter out None
                none_count = len(metric_values) - len(numeric_values)  # Count None
                if numeric_values:
                    metric_min = np.min(numeric_values)
                    metric_max = np.max(numeric_values)
                    metric_avg = np.mean(numeric_values)
                else:
                    metric_min = metric_max = metric_avg = 0

                timeline_stats[key][metric] = {
                    "min": metric_min,
                    "max": metric_max,
                    "avg": metric_avg,
                    "none_count": none_count,
                }

                if self.slices:
                    timeline_stats[key]["type"] = self.slices[key].type
                    timeline_stats[key]["pkt_size"] = self.slices[key].pkt_size

        return timeline_stats

    def compute_overhead(self):
        """percent increase in packet size due to INT"""
        data = {}
        for slice_name, slice in self.slices.items():
            data[slice_name] = {}
            cumulative_overhead = self.cumulative_overhead.get(slice_name, 0)
            overhead_per_packet = cumulative_overhead / self.rx_packets.get(slice_name, 0)
            cumulative_bytes = self.cumulative_bytes.get(slice_name, 0)
            cumulative_hop_count = self.cumulative_hop_count.get(slice_name, 0)
            avg_packet_size = cumulative_bytes / cumulative_hop_count
            original_packet_size = slice.pkt_size
            increase_in_packet_size = max(avg_packet_size - original_packet_size, 0)
            percent_overhead_per_packet = (increase_in_packet_size / original_packet_size) * 100
            data[slice_name]["type"] = slice.type
            data[slice_name]["pkt_size_bytes"] = slice.pkt_size
            data[slice_name]["overhead_per_packet_percent"] = percent_overhead_per_packet
            data[slice_name]["cumulative_overhead_bytes"] = cumulative_overhead
            data[slice_name]["overhead_per_packet_bytes"] = overhead_per_packet

        df = pd.DataFrame.from_dict(data, orient="index")
        df = df.reindex(natsorted(df.index))
        return df

    def compute_overhead_per_metric(self, metric):
        """per-packet overhead (across path) for a metric"""
        data = {}
        for slice_name, slice in self.slices.items():
            data[slice_name] = {"type": slice.type, "pkt_size_bytes": slice.pkt_size}
            cumulative_overhead = self.cumulative_overhead.get(slice_name, 0)
            overhead_per_packet = cumulative_overhead / self.rx_packets.get(slice_name, 0)
            cumulative_hop_count = self.cumulative_hop_count.get(slice_name, 0)
            avg_hop_count_per_packet = cumulative_hop_count / self.rx_packets.get(slice_name, 0)
            bytes_transmitted_per_packet = slice.pkt_size * avg_hop_count_per_packet
            overhead_per_packet_percent = (overhead_per_packet / bytes_transmitted_per_packet) * 100
            data[slice_name]["bytes_transmitted_per_packet"] = bytes_transmitted_per_packet
            data[slice_name]["overhead_per_packet_bytes"] = overhead_per_packet / cfg.NUM_METRICS
            data[slice_name]["overhead_per_packet_percent"] = overhead_per_packet_percent / cfg.NUM_METRICS

        df = pd.DataFrame.from_dict(data, orient="index")
        df = df.reindex(natsorted(df.index))
        return df


class SliceVanillaINTCollector(BaseReceiver):
    def __init__(self, env, slices, name="c1", logger_name="INTCOL"):
        super().__init__(env, name, logger_name)
        self.slices = slices
        self.real_processor = VanillaINTPacketProcessor(env, "real", "slice", slices)

    def receive(self):
        """Process to receive INT reports and log the reception"""
        while True:
            report = yield self.get()
            packet = report.packet
            path = report.path
            self.real_processor.process_packet(packet, path)

    def get_stats(self):
        stats = {
            "rx_packets": self.real_processor.rx_packets,
            "rx_bytes": self.real_processor.rx_bytes,
        }
        type_dict = {}
        pkt_size_dict = {}

        for slice_name, slice in self.slices.items():
            type_dict[slice_name] = slice.type
            pkt_size_dict[slice_name] = slice.pkt_size

        stats.update({"type": type_dict, "pkt_size": pkt_size_dict})
        return stats

    def get_overhead(self):
        return self.real_processor.compute_overhead()

    def get_overhead_per_metric(self, metric):
        return self.real_processor.compute_overhead_per_metric(metric)
    

    def create_hop_telemetry_timeline(self):
        
        dfs = {}
        for slice_name, telemetry_data in self.real_processor.hop_telemetry_data.items():
            hop_names = []
            timelines = []
            for hop_name, datapoints in telemetry_data.items():
                latencies = [d["latency"] for d in datapoints]
                latencies = np.array(latencies)
                latencies = latencies / 1e-6  # convert to us
                hop_names.append(hop_name)
                timelines.append(latencies)

            df = pd.DataFrame({
                'hop_name': hop_names,
                'timeline': timelines,
            }).set_index('hop_name')

            df["min_latency"] = df["timeline"].apply(lambda x: np.min(x))
            df["max_latency"] = df["timeline"].apply(lambda x: np.max(x))

            dfs[slice_name] = df
        
        return dfs


