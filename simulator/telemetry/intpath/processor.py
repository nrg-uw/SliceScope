"""
In-band Network Telemetry (INT) Processor.

This class is responsible for adding INT information to packets using Slicescope headers. The implementation is straightforward and non-selective, meaning that INT information is added to all packets without any filtering or conditional logic.

Key Features:
- Adds INT data to every packet passing through the processor.
- Utilizes Slicescope headers for embedding telemetry information.
- Simple, consistent behavior: no selective INT application.
"""

import logging

import simulator.config as cfg
import simulator.telemetry.hashtable as ht
import simulator.utils.key_utils as key_utils
import simulator.utils.packet_utils as packet_utils
from simulator.telemetry.headers import SlicescopeShimHeader, SlicescopeHopHeader, SlicescopeHopStack, SlicescopePathHeader
from simulator.core.processor import Processor
from simulator.telemetry.intpath.tracer import trace_hop_latency
from simulator.config import TRACE_HOP_LATENCY

logger = logging.getLogger("intsim." + __package__)


class INTPathIngressProcessor(Processor):
    def __init__(self, switch):
        super().__init__(switch)

    def process(self, packet, **kwargs):
        ingress_timestamp = kwargs.get("ingress_timestamp")
        if ingress_timestamp is None:
            raise ValueError("Missing ingress_timestamp in kwargs")

        packet.add_tag("ingress_timestamp", ingress_timestamp)
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - adding metadata in ingress")


class INTEgressProcessor(Processor):
    """EgressProcessor that adds INT information to the packet"""

    def __init__(self, switch, w=50, d=10, key_generation_strategy=None):
        super().__init__(switch)
        self.hash_table = ht.HashTable(w, d)
        self.key_generation_strategy = key_generation_strategy or key_utils.ComplexKeyGenerationStrategy()

    def extract_metadata(self, packet, port):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - extracting metadata")
        ingress_timestamp = packet.tags.get("ingress_timestamp")
        egress_port = port.name
        egress_timestamp = self.env.now

        metadata = {
            "ingress_timestamp": ingress_timestamp,
            "egress_port": egress_port,
            "egress_timestamp": egress_timestamp,
        }

        return metadata

    def add_measurement_tags(self, packet):
        """
        Add measurement tags to the packet for statistical analysis.
        """

        shim_header = packet.headers.get("SlicescopeShimHeader")
        hop_stack_header = packet.headers.get("SlicescopeHopStack")
        path_header = packet.headers.get("SlicescopePathHeader")

        # hop overhead -> overhead due to telemetry bytes transmitted this hop
        # how many bits of telemetry transmitted by this hop?
        # a) shim header
        # b) hop stack
        # c) path header
        hop_overhead_fixed = shim_header.get_size() + hop_stack_header.get_size()
        hop_overhead_variable = path_header.get_size()
        hop_overhead = hop_overhead_fixed + hop_overhead_variable
        cumulative_overhead = packet.tags.get("cumulative_overhead", 0)
        cumulative_overhead += hop_overhead

        # Running sum of total bytes transmitted by each switch including INT headers
        # Dividing this with the number of packets will give us the average per-packet size with INT
        cumulative_bytes = packet.tags.get("cumulative_bytes", 0)
        cumulative_bytes += packet.size

        # Increment hop count
        hop_count = packet.tags.get("hop_count", 0)
        hop_count += 1

        # Add updated tags to the packet
        packet.add_tag("cumulative_overhead", cumulative_overhead)
        packet.add_tag("cumulative_bytes", cumulative_bytes)
        packet.add_tag("hop_count", hop_count)

        # Store cumulative overhead per metric for fair comparison when changing Delta for one metric
        cumulative_overhead_per_metric = packet.tags.get(
            "cumulative_overhead_per_metric",
            {
                "flow_size": 0.0,
                "latency": 0.0,
                "loss": 0.0,
                "jitter": 0.0,
            },
        )

        # For fair comparison for one metric, divide fixed and intermediate overhead across metrics
        if packet.has_telemetry_field("flow_size"):
            # add 4 bytes for intermediate metrics (flow_size)
            hop_overhead_fixed_per_metric = (hop_overhead_fixed + 4) / cfg.NUM_METRICS
        else:
            hop_overhead_fixed_per_metric = hop_overhead_fixed / cfg.NUM_METRICS

        if packet.has_telemetry_field("latency"):
            cumulative_overhead_per_metric["latency"] += hop_overhead_fixed_per_metric + 4
        if packet.has_telemetry_field("loss"):
            cumulative_overhead_per_metric["loss"] += hop_overhead_fixed_per_metric + 4
        if packet.has_telemetry_field("jitter"):
            cumulative_overhead_per_metric["jitter"] += hop_overhead_fixed_per_metric + 4

        packet.add_tag("cumulative_overhead_per_metric", cumulative_overhead_per_metric)

    def add_fixed_telemetry(self, packet):
        """
        Add fixed telemetry headers to the packet.
        Fixed telemetry includes adding all the telemetry headers to the packet.
        As well as the PerHopStack. This should be done at all switches, irrespective of selective INT mechanisms.
        """
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - adding fixed telemetry")
        if packet.headers.get("SlicescopeShimHeader") is None:
            shim_header = SlicescopeShimHeader()
            packet.add_header(shim_header)

        if packet.headers.get("SlicescopeHopStack") is None:
            per_hop_stack = SlicescopeHopStack()
            packet.add_header(per_hop_stack)

        if packet.headers.get("SlicescopePathHeader") is None:
            path_header = SlicescopePathHeader()
            packet.add_header(path_header)

        # update the per-hop stack with the current switch information
        per_hop_stack: SlicescopeHopStack = packet.remove_header("SlicescopeHopStack")
        hop_header = SlicescopeHopHeader()
        hop_header.node = self.switch.name
        per_hop_stack.add_header(hop_header)
        packet.add_header(per_hop_stack)
        packet.show()

    def process(self, packet, **kwargs):
        metadata = self.extract_metadata(packet, kwargs.get("port"))
        self.add_fixed_telemetry(packet)
        # key = self.key_generation_strategy.generate_key(packet, egress_port=metadata["egress_port"])
        key = self.key_generation_strategy.generate_key(packet, egress_port=metadata["egress_port"])
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - generated key={key}")
        self.compute_and_add_telemetry(packet, key, metadata)
        self.add_measurement_tags(packet)

    def lookup_bucket(self, packet, key):
        bucket = self.hash_table.lookup_bucket(key)
        if not bucket:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - hash table miss for key={key}")
            return None
        else:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - hash table hit for key={key}")
                logger.debug(f"bucket={bucket}")
            return bucket

    def compute_and_add_telemetry(self, packet, key, metadata):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - computing and adding telemetry")
        bucket = self.lookup_bucket(packet, key)

        ################################## PHASE1: INTERMEDIATE METRICS ##################################
        intermediate_metrics = self.compute_intermediate_metrics(metadata, packet, bucket)

        ################################## PHASE2: DECISION METRICS ##################################
        decision_metrics = self.compute_decision_metrics(packet, bucket, intermediate_metrics, key)

        ################################### PHASE3: UPDATE ##################################
        self.update_telemetry_in_table(packet, key, intermediate_metrics, decision_metrics)
        self.update_telemetry_in_packet(packet, intermediate_metrics, decision_metrics)

        packet.show()

    def compute_intermediate_metrics(self, metadata, packet, bucket):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - calculating intermediate metrics")
        intermediate_metrics = {}
        hop_latency = self.compute_hop_latency(packet, metadata)
        flow_size_ph = self.compute_field_previous_hop(packet, bucket, "flow_size")
        flow_size_emb = self.compute_field_emb(packet, bucket, "flow_size")
        flow_size_curr = self.compute_field_current(packet, "flow_size", flow_size_emb, packet.original_size)
        hop_loss = self.compute_hop_loss(packet, flow_size_ph, flow_size_curr)
        hop_latency_emb = self.compute_field_emb(packet, bucket, "hop_latency")
        hop_jitter = self.compute_hop_jitter(packet, hop_latency_emb, hop_latency)

        intermediate_metrics["hop_latency"] = hop_latency
        intermediate_metrics["hop_loss"] = hop_loss
        intermediate_metrics["hop_jitter"] = hop_jitter
        intermediate_metrics["flow_size_ph"] = flow_size_ph
        intermediate_metrics["flow_size_current"] = flow_size_curr

        if TRACE_HOP_LATENCY:
            trace_hop_latency(packet, self.switch.name, self.env.now, hop_latency)

        return intermediate_metrics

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

        decision_metrics["latency_curr"] = (latency_curr, False)
        decision_metrics["loss_curr"] = (loss_curr, False)
        decision_metrics["jitter_curr"] = (jitter_curr, False)

        return decision_metrics

    def update_telemetry_in_table(self, packet, key, intermediate_metrics, decision_metrics):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - updating telemetry in table")

        hop_latency = intermediate_metrics["hop_latency"]
        flow_size_current = intermediate_metrics["flow_size_current"]
        flow_size_ph = intermediate_metrics["flow_size_ph"]

        latency_curr, omit_latency = decision_metrics["latency_curr"]
        loss_curr, omit_loss = decision_metrics["loss_curr"]
        jitter_curr, omit_jitter = decision_metrics["jitter_curr"]

        data = {}
        if hop_latency is not None:
            data["hop_latency_emb"] = hop_latency
        if flow_size_current is not None:
            data["flow_size_emb"] = flow_size_current
        if flow_size_ph is not None:
            data["flow_size_ph"] = flow_size_ph

        if latency_curr is not None and not omit_latency:
            data["latency_emb"] = latency_curr
        if loss_curr is not None and not omit_loss:
            data["loss_emb"] = loss_curr
        if jitter_curr is not None and not omit_jitter:
            data["jitter_emb"] = jitter_curr

        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - updating data in table")
            logger.debug(f"data={data}")

        self.hash_table.update_buckets(key, data)

    def update_telemetry_in_packet(self, packet, intermediate_metrics, decision_metrics):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - updating telemetry in packet")
        flow_size_current = intermediate_metrics["flow_size_current"]

        latency_curr, omit_latency = decision_metrics["latency_curr"]
        loss_curr, omit_loss = decision_metrics["loss_curr"]
        jitter_curr, omit_jitter = decision_metrics["jitter_curr"]

        packet_data = {}
        if flow_size_current is not None:
            packet_data["flow_size"] = flow_size_current
        if latency_curr is not None and not omit_latency:
            packet_data["latency"] = latency_curr
        if loss_curr is not None and not omit_loss:
            packet_data["loss"] = loss_curr
        if jitter_curr is not None and not omit_jitter:
            packet_data["jitter"] = jitter_curr

        packet.update_path_stack(packet_data)

    def is_first_hop(self, packet):
        """
        Check if the packet is at the first hop.
        Length of the per-hop stack is used to determine if the packet has reached the first hop.
        It should be 1 if the packet has not visited any other switch.
        """
        per_hop_stack = packet.headers.get("SlicescopeHopStack")
        return len(per_hop_stack.stack) == 1

    def is_first_packet(self, packet):
        """
        Check if the packet is the first packet in the flow.
        Check the name of the packet to determine if it is the first packet.
        If it contains p1, it is the first packet.
        """
        return "p1" in packet.name

    def initialize_field_previous_hop(self, packet, field_name):
        if not (self.is_first_hop(packet) or self.is_first_packet(packet)):
            if cfg.DEBUG:
                logger.warning(f"{self.switch} {packet} - {field_name} previous hop missing")
        else:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - {field_name} previous hop not found, initializing")

        field_value = 0
        return field_value

    def compute_field_previous_hop(self, packet, bucket, field_name):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - computing {field_name} previous hop")

        field_value = self.compute_field_previous_hop_from_packet(packet, field_name)
        if field_value is None:
            field_value = bucket.get(field_name) if bucket else None
            if field_value is None:
                field_value = self.initialize_field_previous_hop(packet, field_name)

            # handle special case for flow_size
            if field_name == "flow_size":
                field_value += packet.original_size

        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - {field_name} previous hop={field_value}")
        return field_value

    def compute_field_previous_hop_from_packet(self, packet, field_name):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - looking up {field_name} in packet")
        field_value = packet_utils.lookup_field_in_packet(packet, field_name)
        if field_value is not None:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - {field_name}={field_value} found in packet")
        else:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - {field_name} not found in packet")
        return field_value

    def compute_field_current(self, packet, field_name, field_value_prev, increment):
        """
        Compute the current field value based on the previous field value and an increment.
        Example:
            - e2e lat curr ← e2e lat prev + hop latency.
            - flow size curr ← flow size emb + pkt len.  # from previous packet, not previous hop
            - e2e loss curr ← e2e loss prev + loss.
            - e2e pdv curr ← e2e pdv prev + pdv.
        """
        if field_value_prev is not None and increment is not None:
            field_value_curr = field_value_prev + increment
        else:
            field_value_curr = None

        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - {field_name}_current={field_value_curr}")
        return field_value_curr

    def compute_field_emb(self, packet, bucket, field_name):
        """
        Compute the embedded value of a field based on hash table lookup.
        Args:
            key: Key used to look up the field in the hash table
            field_name: Name of the field to look up. Note that the field name should not contain the "_emb" suffix.
        """
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - computing {field_name}_emb from table")

        field_name_emb = self.append_emb_suffix(field_name)
        field_emb = bucket.get(field_name_emb) if bucket else None
        if field_emb is not None:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - {field_name_emb}={field_emb} found in table")
        else:
            # field_emb is not found in the hash table
            if not (self.is_first_hop(packet) or self.is_first_packet(packet)):
                if cfg.DEBUG:
                    logger.debug(f"{self.switch} {packet} - {field_name_emb} missing")
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - {field_name_emb} not found in table, initializing")
            field_emb = 0
        return field_emb

    def append_previous_hop_suffix(self, field_name):
        """
        Attach the "_ph" suffix to the field name.
        This suffix is used for to denote previous hop (ph) fields in the hash table.
        """
        return f"{field_name}_ph"

    def append_emb_suffix(self, field_name):
        """
        Attach the "_emb" suffix to the field name.
        This suffix is used for embedded fields in the hash table.
        """
        return f"{field_name}_emb"

    def compute_hop_latency(self, packet, metadata):
        hop_latency = metadata["egress_timestamp"] - metadata["ingress_timestamp"]
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - hop_latency={hop_latency}")
        return hop_latency

    def compute_hop_loss(self, packet, flow_size_ph, flow_size_current):
        if flow_size_ph is not None and flow_size_current is not None:
            hop_loss = max(0, flow_size_ph - flow_size_current)
        else:
            hop_loss = 0

        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - hop_loss={hop_loss}")

        return hop_loss

    def compute_hop_jitter(self, packet, hop_latency_emb, hop_latency):
        """
        Compute hop jitter.
        hop_latency_emb is the hop latency from the previous packet, which we lookup in the hash table.
        """
        if hop_latency_emb is not None:
            hop_jitter = hop_latency_emb - hop_latency
        else:
            hop_jitter = 0
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - hop_jitter={hop_jitter}")
        return hop_jitter

    def update_field_in_packet(self, packet, field_name, field_curr, field_omit=False):
        """Update a field in the packet if it is not omitted."""
        if not field_omit:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - updating {field_name}={field_curr} in packet")
            packet_utils.update_field_in_packet(packet, field_name, field_curr)
        else:
            if cfg.DEBUG:
                logger.debug(f"{self.switch} {packet} - removing {field_name} from packet")
            packet_utils.delete_field_in_packet(packet, field_name)
