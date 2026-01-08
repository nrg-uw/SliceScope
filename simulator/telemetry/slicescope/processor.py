"""
SliceScope Processor.
"""

from collections import defaultdict
import simulator.config as cfg
from simulator.telemetry.intpath import INTPathIngressProcessor
from simulator.telemetry.deltaint import DeltaINTEgressProcessor
from simulator.telemetry.slicescope.stats import SlicescopeStatsProcessor
import logging
import simulator.utils.key_utils as key_utils
import simulator.utils.log_utils as log_utils

logger = logging.getLogger("intsim." + __package__)


class SlicescopeIngressProcessor(INTPathIngressProcessor):
    def __init__(self, switch):
        super().__init__(switch)


class SlicescopeEgressProcessor(DeltaINTEgressProcessor):
    """EgressProcessor that adds INT information to the packet"""

    def __init__(self, switch, deltas=None, w=3, d=2, key_generation_strategy=None, optimizer_timeout=5):
        """
        Initialize the DeltaINTEgressProcessor.
        Args:
            switch (Switch): the switch that the processor is attached to
            deltas (dict[str, dict]): the delta values for slice. For each slice, there is a dictionary of delta values for each metric.
            w (int): the number of buckets in each hash table. Default is 20.
            d (int): the number of hash tables. Default is 4.
        """
        deltas = self.assign_default_deltas() if deltas is None else deltas
        key_generation_strategy = (
            key_generation_strategy
            if key_generation_strategy is not None
            else key_utils.SliceScopeKeyGenerationStrategy()
        )

        super().__init__(switch, deltas, w, d, key_generation_strategy=key_generation_strategy)
        self.stats_processor = SlicescopeStatsProcessor(self.env, switch, w, d, timeout=optimizer_timeout)  # was 50

        self.switch_dict = {}  # store reference to other switches; helps update table miss
        self.omits_skipped_due_to_table_miss = 0

        # for results; not part of slicescope implementation
        self.table_lookups = 0
        self.table_misses = 0
        self.has_table_miss_happened_for_this_packet = False

    def assign_default_deltas(self):
        """Assign default delta values for all slices."""
        default_value = {
            "latency": 0,
            "loss": 0,
            "jitter": 0,
            "flow_size": 0,
        }

        # Use defaultdict to automatically assign the default value for any slice
        deltas = defaultdict(lambda: default_value.copy())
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

        self.update_table_miss_stats(packet, bucket)

        if bucket is not None:
            table_miss = bucket.get("table_miss")  # downstream switch has table miss
            if table_miss is not None and table_miss == 1:
                
                self.omits_skipped_due_to_table_miss += 1
                data = {"table_miss": 0}  # reset table miss
                self.hash_table.update_buckets(key, data)

                omit_latency = False
                omit_jitter = False
                omit_loss = False

        decision_metrics["latency_curr"] = (latency_curr, omit_latency)
        decision_metrics["loss_curr"] = (loss_curr, omit_loss)
        decision_metrics["jitter_curr"] = (jitter_curr, omit_jitter)

        self.update_stats(packet, key, decision_metrics)
        if self.has_table_miss_happened_for_this_packet:
            self.do_table_miss_procedure(key, packet)
            self.has_table_miss_happened_for_this_packet = False  # reset for next packet

        return decision_metrics

    def update_stats(self, packet, key, decision_metrics):
        self.stats_processor.update(packet, key, decision_metrics)

    def update_table_miss_stats(self, packet, bucket):
        self.table_lookups += 1  # every packet does a lookup
        if bucket is None:
            if not (self.is_first_hop(packet) or self.is_first_packet(packet)):
                # logger.warning(f"Detected table-miss event at {self.switch} {packet}")
                self.table_misses += 1
                self.has_table_miss_happened_for_this_packet = True

    def do_table_miss_procedure(self, key, packet):
        """
        Send notification to upstream switch.
        """
        per_hop_stack = packet.headers.get("SlicescopeHopStack").stack
        if len(per_hop_stack) >= 2:
            for hop_header in reversed(per_hop_stack[:-1]):
                upstream_node = hop_header.node
                upstream_switch_object = self.switch_dict.get(upstream_node)
                if upstream_switch_object:
                    upstream_hash_table = upstream_switch_object.egress_processors[0].hash_table
                    upstream_bucket = upstream_hash_table.lookup_bucket(key)
                    if upstream_bucket is not None:
                        # we have found a bucket which contains value, else continue
                        data = {"table_miss": 1}
                        upstream_hash_table.update_buckets(key, data)
                        if cfg.DEBUG: logger.debug(f"{self.switch} {packet} - updated upstream hash table with table miss")
                        break


    def compute_delta_and_set_omit(self, packet, bucket, field_name, field_emb, field_current):
        """Compute the current and embedded values for a given field."""
        if bucket is not None:
            slice_name = packet.flow.tags["slice"]
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - computing delta for {slice_name} {field_name}")
            field_delta = abs(field_current - field_emb)
            threshold_delta = self.deltas[slice_name][field_name]  # type: ignore
            omit_field = field_delta < threshold_delta
            if cfg.DEBUG:
                logger.debug(
                    f"{self.switch} {packet} - {field_name} " f"𝝳={field_delta} (𝝙={threshold_delta}) omit={omit_field}"
                )
        else:
            omit_field = False
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - omit_{field_name}={omit_field} due to table miss")
        return omit_field
