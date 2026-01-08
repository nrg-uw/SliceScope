"""
DeltaINT
"""

import simulator.config as cfg
from simulator.telemetry.intpath import INTEgressProcessor, INTPathIngressProcessor
import logging
import simulator.utils.log_utils as log_utils

logger = logging.getLogger("intsim." + __package__)


class DeltaINTIngressProcessor(INTPathIngressProcessor):
    def __init__(self, switch):
        super().__init__(switch)


class DeltaINTEgressProcessor(INTEgressProcessor):
    """EgressProcessor that adds INT information to the packet"""

    def __init__(self, switch, deltas=None, w=3, d=2, key_generation_strategy=None):
        """
        Initialize the DeltaINTEgressProcessor.
        Args:
            switch (Switch): the switch that the processor is attached to
            deltas (dict): the delta values for each metric. There is one delta value for each metric, common across all switches, and shared by all slices.
            w (int): the number of buckets in each hash table. Default is 3.
            d (int): the number of hash tables. Default is 2.
        """
        super().__init__(switch, w, d, key_generation_strategy=key_generation_strategy)
        self.deltas = deltas if deltas is not None else self.assign_default_deltas()

    def assign_default_deltas(self):
        """
        Create a dictionary of default delta values for each slice type and metric.
        Indexed by slice type -> metric -> delta value (float, default 0.0).
        """
        if cfg.DEBUG:
            logger.debug(f"{self.switch} - assigning default deltas")
        
        slice_types = ["eMBB", "URLLC", "mMTC"]
        metrics = ["latency", "loss", "jitter", "flow_size"]
        deltas = {}
        for slice_type in slice_types:
            deltas[slice_type] = {}
            for metric in metrics:
                deltas[slice_type][metric] = 0.0  # default delta value
        return deltas

    def compute_decision_metrics(self, packet, bucket, intermediate_metrics, key):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - computing decision metrics")
        decision_metrics = {}  # stores tuple of (value, omit)

        hop_latency = intermediate_metrics["hop_latency"]
        hop_loss = intermediate_metrics["hop_loss"]
        hop_jitter = intermediate_metrics["hop_jitter"]
        flow_size_current = intermediate_metrics["flow_size_current"]

        latency_ph = self.compute_field_previous_hop(packet, bucket, "latency")
        loss_ph = self.compute_field_previous_hop(packet, bucket, "loss")
        jitter_ph = self.compute_field_previous_hop(packet, bucket, "jitter")

        latency_curr = self.compute_field_current(packet, "latency", latency_ph, hop_latency)
        loss_curr = self.compute_field_current(packet, "loss", loss_ph, hop_loss)
        jitter_curr = self.compute_field_current(packet, "jitter", jitter_ph, hop_jitter)

        latency_emb = self.compute_field_emb(packet, bucket, "latency")
        loss_emb = self.compute_field_emb(packet, bucket, "loss")
        jitter_emb = self.compute_field_emb(packet, bucket, "jitter")

        omit_latency = self.compute_delta_and_set_omit(packet, bucket, "latency", latency_emb, latency_curr)
        omit_loss = self.compute_delta_and_set_omit(packet, bucket, "loss", loss_emb, loss_curr)
        omit_jitter = self.compute_delta_and_set_omit(packet, bucket, "jitter", jitter_emb, jitter_curr)

        decision_metrics["latency_curr"] = (latency_curr, omit_latency)
        decision_metrics["loss_curr"] = (loss_curr, omit_loss)
        decision_metrics["jitter_curr"] = (jitter_curr, omit_jitter)

        return decision_metrics

    def compute_delta_and_set_omit(self, packet, bucket, field_name, field_emb, field_current):
        """Compute the current and embedded values for a given field."""
        if bucket is not None:
            field_delta = abs(field_current - field_emb)
            slice_type = packet.flow.tags["slice_type"]
            omit_field = field_delta < self.deltas[slice_type][field_name]
            if cfg.DEBUG:
                logger.debug(
                    f"{self.switch} {packet} - {field_name}_delta={field_delta} omit_{field_name}={omit_field}"
                )
        else:
            omit_field = False
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - omit_{field_name}={omit_field} due to table miss")
        return omit_field
