""" 
Collector module for telemetry data. 
Collects telemetry data from INT reports and processes it.
"""

from simulator.telemetry.intpath import INTCollector, SliceINTCollector
from simulator.telemetry.intpath.collector import PacketProcessor
from collections import defaultdict


class InferringPacketProcessor(PacketProcessor):
    def __init__(self, env, name, key_type, slices=None):
        super().__init__(env, name, key_type, slices)
        self.inferred_fields_count = {}  # Nested dictionaries replaced with regular dictionaries
        self.latest_field_values = {}

    def extract_telemetry_from_packet(self, packet, key, path):
        latency, jitter, loss = super().extract_telemetry_from_packet(packet, key, path)

        # Ensure keys exist in `inferred_fields_count`
        if key not in self.inferred_fields_count:
            self.inferred_fields_count[key] = {"latency": 0, "jitter": 0, "loss": 0}

        # Ensure keys exist in `latest_field_values`
        if key not in self.latest_field_values:
            self.latest_field_values[key] = {}
        if path not in self.latest_field_values[key]:
            self.latest_field_values[key][path] = {}

        # Process latency
        if latency is None:
            latency = self.get_last_data_for_path(key, path, "latency")
            self.inferred_fields_count[key]["latency"] += 1
        else:
            self.latest_field_values[key][path]["latency"] = latency

        # Process jitter
        if jitter is None:
            jitter = self.get_last_data_for_path(key, path, "jitter")
            self.inferred_fields_count[key]["jitter"] += 1
        else:
            self.latest_field_values[key][path]["jitter"] = jitter

        # Process loss
        if loss is None:
            loss = self.get_last_data_for_path(key, path, "loss")
            self.inferred_fields_count[key]["loss"] += 1
        else:
            self.latest_field_values[key][path]["loss"] = loss

        return latency, jitter, loss

    def get_last_data_for_path(self, key, path, field):
        # Return the field value if it exists, otherwise return None
        return self.latest_field_values.get(key, {}).get(path, {}).get(field)


class DeltaINTCollector(INTCollector):
    def __init__(self, env):
        super().__init__(env, logger_name="DELTACOL")
        self.real_processor = InferringPacketProcessor(env, "real", "flow")
        self.mock_processor = InferringPacketProcessor(env, "mock", "flow")

    def get_stats(self):
        stats = super().get_stats()
        stats["inferred_fields_count"] = self.real_processor.inferred_fields_count
        stats["inferred_fields_count_mock"] = self.mock_processor.inferred_fields_count
        return stats


class SliceDeltaINTCollector(SliceINTCollector):
    def __init__(self, env, slices, slice_slas_df, logger_name="DELTACOL"):
        super().__init__(env, slices, slice_slas_df, name="c1", logger_name=logger_name)
        self.slices = slices
        self.real_processor = InferringPacketProcessor(env, "real", "slice", slices)
        self.mock_processor = InferringPacketProcessor(env, "mock", "slice", slices)

    def get_stats(self):
        """Return % of inferred telemetry fields for each slice"""
        inferred_fields_percent = {}
        for slice_name, metric_dict in self.real_processor.inferred_fields_count.items():
            inferred_fields_percent[slice_name] = {}
            inferred_fields_percent[slice_name]["slice_type"] = self.slices[slice_name].type
            for metric, inferred_count in metric_dict.items():
                total_count = self.real_processor.rx_packets[slice_name]
                inferred_percent = (inferred_count / total_count) * 100 if total_count > 0 else 0
                inferred_fields_percent[slice_name][f"{metric}_inferred_percent"] = inferred_percent
        return inferred_fields_percent
