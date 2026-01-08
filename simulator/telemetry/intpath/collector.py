""" 
Collector module for telemetry data. 
Collects telemetry data from INT reports and processes it.
"""

import logging
from collections import defaultdict
from scipy import stats
from collections import deque

import numpy as np
import pandas as pd
from natsort import natsorted

from simulator.core.receiver import BaseReceiver
import simulator.config as cfg

logger = logging.getLogger("intsim." + __package__)


class PacketProcessor:
    def __init__(self, env, name, key_type, slices=None):
        self.env = env
        self.name = name  # real or mock
        self.key_type = key_type  # flow or slice
        self.slices = slices
        self.sliding_window_size = cfg.SLIDING_WINDOW_SIZE

        self.telemetry_data = defaultdict(
            lambda: {
                "timestamps": deque(maxlen=self.sliding_window_size),
                "latency": deque(maxlen=self.sliding_window_size),
                "jitter": deque(maxlen=self.sliding_window_size),
                "loss": deque(maxlen=self.sliding_window_size),
            }
        )
        self.rx_packets = defaultdict(int)
        self.rx_bytes = defaultdict(float)

        self.slice_to_flow_map = defaultdict(list)
        self.cumulative_hop_count = defaultdict(int)  # how many hops were traversed in total
        self.cumulative_packet_overhead = defaultdict(float)  # how much total additional bytes were transmitted for telemetry
        self.cumulative_bytes = defaultdict(float)  # how many bytes transmitted total including INT
        self.cumulative_packet_overhead_metric = defaultdict(lambda: defaultdict(float))  # per-packet overhead, cumulative across packets for a metric

        if key_type == "slice" and not slices:
            raise ValueError("Slices must be provided for slice key type")

        self.path_map = {}

    def get_key(self, packet):
        return packet.flow.name if self.key_type == "flow" else packet.flow.tags.get("slice", "default_slice")

    def update_telemetry_data(self, key, timestamp, latency, jitter, loss):
        data = self.telemetry_data[key]  # key is slice or flow
        data["timestamps"].append(timestamp)
        data["latency"].append(latency)
        data["jitter"].append(jitter)
        data["loss"].append(loss)


    def process_packet(self, packet, path):
        key = self.get_key(packet)
        self.rx_packets[key] += 1
        self.rx_bytes[key] += packet.size
        # self.rx_bytes_no_int[key] += packet.original_size

        if self.key_type == "slice":
            slice_name = packet.flow.tags.get("slice", "default_slice")
            self.slice_to_flow_map[slice_name].append(packet.flow.name)

        latency, jitter, loss = self.extract_telemetry_from_packet(packet, key, path)
        latency = latency + cfg.PROPAGATION_DELAY_TN  # add simplified model of prop delay

        if loss:
            loss = (loss / self.rx_bytes[key]) * 100  # convert to percentage

        if any(v is None for v in [latency, jitter, loss]):
            logger.error(f"Missing telemetry data in packet {packet}")

        self.extract_telemetry_from_tags(packet, key)
        self.update_telemetry_data(key, timestamp=self.env.now, latency=latency, jitter=jitter, loss=loss)

        if not key in self.path_map:
            self.path_map[key] = {}
        if not path in self.path_map[key]:
            self.path_map[key][path] = 0

        self.path_map[key][path] += 1

    def extract_telemetry_from_packet(self, packet, key, path):
        path_header = packet.headers.get("SlicescopePathHeader")
        if path_header:
            latency = path_header.get_field("latency")
            jitter = path_header.get_field("jitter")
            if jitter is not None:
                jitter = abs(jitter)
            loss = path_header.get_field("loss")
        else:
            latency = jitter = loss = None
        return latency, jitter, loss

    def extract_telemetry_from_tags(self, packet, key):
        self.cumulative_hop_count[key] += packet.tags.get("hop_count", 0)
        self.cumulative_packet_overhead[key] += packet.tags.get("cumulative_overhead", 0)  # for a slice
        self.cumulative_bytes[key] += packet.tags.get("cumulative_bytes", 0)
        for metric in cfg.METRIC_LIST:
            self.cumulative_packet_overhead_metric[key][metric] += packet.tags.get("cumulative_overhead_per_metric").get(
                metric, 0
            )

    def create_timeline(self, metric):
        timeline = {}

        # Iterate over telemetry data for each key
        for key, entry in self.telemetry_data.items():
            
            # Select the correct metric array based on the input argument
            if metric == "latency":
                metric_data = entry["latency"]
            elif metric == "jitter":
                metric_data = entry["jitter"]
            elif metric == "loss":
                metric_data = entry["loss"]
            else:
                raise ValueError(f"Unknown metric: {metric}")

            # Only include up to the current_index to avoid unfilled entries
            timeline[key] = list(zip(entry["timestamps"], metric_data))

        return timeline

    def get_timeline_stats(self):
        timeline_stats = {}
        metrics = {
            "latency": "ms",
            "jitter": "ms",
            "loss": "percent",
        }

        for key, telemetry in self.telemetry_data.items():
            # Initialize stats for the current key
            stats = {}

            # Add slice-related information if available
            if self.slices:
                slice_info = self.slices.get(key, {})
                stats.update({
                    "slice_type": getattr(slice_info, "type", None),
                    "pkt_size": getattr(slice_info, "pkt_size", None),
                })

            # Process each metric
            for metric, unit in metrics.items():
                metric_timeline = self.create_timeline(metric).get(key, [])
                metric_values = [d[1] for d in metric_timeline]
                numeric_values = [v for v in metric_values if v is not None]

                # Compute max value and count None values
                metric_max = np.max(numeric_values) if numeric_values else 0
                none_count = len(metric_values) - len(numeric_values)

                # Add computed values to stats
                stats[f"{metric}_{unit}"] = metric_max * 1e3 if unit == "ms" else metric_max
                # stats[f"{metric}_none_count"] = none_count  # sanity check

            timeline_stats[key] = stats

        return timeline_stats

    def compute_overhead_metric(self, metric):
        """per-packet overhead (across path) for a metric"""
        data = {}
        for slice_name, slice in self.slices.items():
            data[slice_name] = {}
            data[slice_name]["slice_type"] = slice.type
            data[slice_name]["pkt_size_bytes"] = slice.pkt_size
            
            if not self.rx_packets.get(slice_name, 0) > 0:
                data[slice_name]["pkt_overhead_bytes"] = 0
                continue
                
            cumulative_packet_overhead = self.cumulative_packet_overhead_metric.get(slice_name, {}).get(metric, 0)
            overhead_per_packet = cumulative_packet_overhead / self.rx_packets.get(slice_name, 0)
            data[slice_name]["pkt_overhead_bytes"] = overhead_per_packet
  
        return data


class INTCollector(BaseReceiver):
    def __init__(self, env, name="c1", logger_name="INTCOL"):
        super().__init__(env, name, logger_name)
        self.real_processor = PacketProcessor(env, "real", "flow")
        self.mock_processor = PacketProcessor(env, "mock", "flow")

    def get_mock_packet(self, packet):
        return packet.tags.get("mock_packet")

    def receive(self):
        """Process to receive INT reports and log the reception"""
        while True:
            report = yield self.get()
            packet = report.packet
            mock_packet = self.get_mock_packet(packet)
            path = report.path
            self.real_processor.process_packet(packet, path)
            self.mock_processor.process_packet(mock_packet, path)

    def get_stats(self):
        stats = {
            "rx_packets": self.real_processor.rx_packets,
            "rx_bytes": self.real_processor.rx_bytes,
            "rx_packets_mock": self.mock_processor.rx_packets,
            "rx_bytes_mock": self.mock_processor.rx_bytes,
        }
        return stats

    
    def get_overhead_metric(self, metric):
            return self.real_processor.compute_overhead_metric(metric)
 
            
class RunningStats:
    def __init__(self):
        self.total = 0.0  # Running total
        self.count = 0    # Number of samples
        self.mean = 0.0

    def update(self, value):
        """Update the running stats with a new value."""
        self.count += 1
        self.total += value
        self.mean = self.total / self.count if self.count > 0 else 0

class SliceINTCollector(INTCollector):
    def __init__(self, env, slices, slice_slas_df, name="c1", logger_name="INTCOL"):
        super().__init__(env, name, logger_name)
        self.slices = slices
        self.slice_slas_df = slice_slas_df
        self.real_processor = PacketProcessor(env, "real", "slice", slices)
        self.mock_processor = PacketProcessor(env, "mock", "slice", slices)

        self.tolerance_violations_count = {}  # metric -> slice -> count
        self.error_percent = {}  # metric -> slice -> error percent

    def receive(self):
        """Process to receive INT reports and log the reception"""
        while True:
            report = yield self.get()
            packet = report.packet
            mock_packet = self.get_mock_packet(packet)
            path = report.path
            self.real_processor.process_packet(packet, path)
            self.mock_processor.process_packet(mock_packet, path)
            slice_name = self.real_processor.get_key(packet)

            for metric in cfg.METRIC_LIST:
                if metric not in self.error_percent:
                    self.error_percent[metric] = {}

                if slice_name not in self.error_percent[metric]:
                    self.error_percent[metric][slice_name] = RunningStats()
                    
                packet_error, error_percent = self.compute_packet_error_metric(metric, slice_name)
                self.error_percent[metric][slice_name].update(error_percent)
                self.compute_tolerlance_violations_metric(metric, slice_name, packet_error)

    def get_stats(self):
        stats = {}
        for slice_name, slice in self.slices.items():
            stats[slice_name] = {}
            stats[slice_name]["slice_type"] = slice.type
            stats[slice_name]["pkt_size"] = slice.pkt_size
            stats[slice_name]["rx_packets"] = self.real_processor.rx_packets[slice_name]

        return stats

    def compute_packet_error_metric(self, metric, slice_name):
        measured_data = self.real_processor.telemetry_data[slice_name]
        measured_timestamp = measured_data["timestamps"][-1]
        measured_value = measured_data[metric][-1]

        mock_timestamp = self.mock_processor.telemetry_data[slice_name]["timestamps"][-1]
        mock_value = self.mock_processor.telemetry_data[slice_name][metric][-1]

        if measured_timestamp == mock_timestamp:
            error = np.abs(measured_value - mock_value)
            # percentage error with the idea that running stats will compute MAPE
            error_percent = (error / mock_value) * 100 if mock_value > 0 else 0

        return error, error_percent
    
    def get_error_metric(self, metric):
        """Return the MAPE (averaged across packets) for each slice for a metric"""
        error_stats = {}
        for slice_name, running_stats in self.error_percent[metric].items():
            error_stats[slice_name] = {}
            error_percent = running_stats.mean
            error_stats[slice_name]["slice_type"] = self.slices[slice_name].type
            error_stats[slice_name]["error_percent"] = error_percent
            


        return error_stats
    
    def compute_tolerlance_violations_metric(self, metric, slice_name, packet_error):
        # packet_error is the pointwise error abs(measured - actual ) for a packet
        slice_type = self.slices[slice_name].type
        error_tolerance = cfg.error_tolerances[metric][slice_type]

        if not metric in self.tolerance_violations_count:
                self.tolerance_violations_count[metric] = {}
        if not slice_name in self.tolerance_violations_count[metric]:
            self.tolerance_violations_count[metric][slice_name] = 0

        sla_value = self.slice_slas_df[metric][slice_name]

        # convert to ms if metric is latency or jitter to be consistent with sla values
        if metric == "latency" or metric == "jitter":
            packet_error = packet_error * 1e3  # convert to ms

        # express error as a percentage of the sla value
        error_percent_sla = (packet_error / sla_value) * 100 if sla_value > 0 else 0

        if error_percent_sla > error_tolerance:
            self.tolerance_violations_count[metric][slice_name] += 1

    def get_tolerance_violations_metric(self, metric):
        """Return the percent of packets that violate the error tolerance for each slice for a metric"""
        violations_stats = {}
        for slice_name, count in self.tolerance_violations_count[metric].items():
            violations_stats[slice_name] = {}
            total_packets = self.real_processor.rx_packets[slice_name]
            violations_stats[slice_name]["slice_type"] = self.slices[slice_name].type
            violations_stats[slice_name]["violations_percent"] = (count / total_packets) * 100 if total_packets > 0 else 0
        return violations_stats
            
