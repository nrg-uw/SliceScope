"""
Vanilla INT (i.e., per-hop INT).
Adds telemetry information at each hop i.e., no path aggregation.
"""

import simulator.config as cfg
from simulator.telemetry.intpath import INTEgressProcessor, INTPathIngressProcessor
from simulator.telemetry.int.headers import VanillaINTPerHopHeader, VanillaINTPerHopStack, VanillaINTPathHeader
import logging
import simulator.utils.log_utils as log_utils
import simulator.utils.key_utils as ku

logger = logging.getLogger("intsim." + __package__)


class VanillaINTIngressProcessor(INTPathIngressProcessor):
    def __init__(self, switch):
        super().__init__(switch)


def show_packet(packet):
    if cfg.DEBUG:
        nodes = []
        path_header_items = ""
        per_hop_info = []

        for header in packet.headers.values():
            if isinstance(header, VanillaINTPerHopStack):
                nodes = [hop.node for hop in header.stack]
                per_hop_info = [
                    f"(node={hop.node}, latency={hop.latency}, loss={hop.loss}, jitter={hop.jitter})"
                    for hop in header.stack
                ]
            elif isinstance(header, VanillaINTPathHeader):
                path_header_items = ", ".join(f"{k}={v:.2f}" for k, v in header.stack.items())

        parts = []
        if nodes:
            parts.append(f"path=[{', '.join(nodes)}]")
        if path_header_items:
            parts.append(f"path_items={{{path_header_items}}}")
        if per_hop_info:
            parts.append(f"per_hop_info=[{', '.join(per_hop_info)}]")

        logger.debug(f"{packet.name}([{', '.join(parts)}])")


class VanillaINTKeyGenerationStrategy(ku.KeyGenerationStrategy):
    def generate_key(self, packet, **kwargs) -> str:
        """Based on slicescope key generation strategy, but modified since using different headers"""
        slice_name = packet.tags.get("slice")
        egress_port = kwargs.get("egress_port", "")

        path = []
        per_hop_stack = packet.headers.get("VanillaINTPerHopStack")
        if per_hop_stack:
            path = [hop.node for hop in per_hop_stack.stack]

        if "." in egress_port:
            _, port = egress_port.split(".", 1)

        path_str = "".join(path)
        return f"{slice_name}-{path_str}-{port}"


class VanillaINTEgressProcessor(INTEgressProcessor):
    """EgressProcessor that adds INT information to the packet"""

    def __init__(self, switch, deltas=None, w=3, d=2, key_generation_strategy=None):
        """
        Initialize the VanillaINTEgressProcessor.
        Args:
            switch (Switch): the switch that the processor is attached to
            deltas (dict): the delta values for each metric. There is one delta value for each metric, common across all switches, and shared by all slices.
            w (int): the number of buckets in each hash table. Default is 3.
            d (int): the number of hash tables. Default is 2.
        """
        key_generation_strategy = VanillaINTKeyGenerationStrategy()
        super().__init__(switch, w, d, key_generation_strategy=key_generation_strategy)

    def add_measurement_tags(self, packet):

        hop_stack_header = packet.headers.get("VanillaINTPerHopStack")
        path_header = packet.headers.get("VanillaINTPathHeader")

        # hop overhead -> overhead due to telemetry bytes transmitted this hop
        # how many bits of telemetry transmitted by this hop?
        # a) hop stack
        # b) path header

        hop_overhead = hop_stack_header.get_size() + path_header.get_size()

        # cumulative overhead is the cumulative hop overhead
        # this is the total number of bits that have been transmitted for telemetry so far along the path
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

    def do_table_miss_procedure(self, packet):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - adding fixed telemetry")

        if packet.headers.get("VanillaINTPerHopStack") is None:
            per_hop_stack = VanillaINTPerHopStack()
            packet.add_header(per_hop_stack)

        if packet.headers.get("VanillaINTPathHeader") is None:
            path_header = VanillaINTPathHeader()
            packet.add_header(path_header)

        per_hop_stack: VanillaINTPerHopStack = packet.remove_header("VanillaINTPerHopStack")
        hop_header = VanillaINTPerHopHeader()
        hop_header.node = self.switch.name
        per_hop_stack.add_header(hop_header)
        packet.add_header(per_hop_stack)
        show_packet(packet)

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

        show_packet(packet)

    def compute_decision_metrics(self, packet, bucket, intermediate_metrics, key):
        """No decision metric calculation in VanillaINT"""
        return {}

    def compute_intermediate_metrics(self, metadata, packet, bucket):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - calculating intermediate metrics")
        intermediate_metrics = {}
        hop_latency = self.compute_hop_latency(packet, metadata)
        flow_size_ph = self.get_flow_size_ph(packet)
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
        return intermediate_metrics

    def get_flow_size_ph(self, packet):
        path_header = packet.headers.get("VanillaINTPathHeader")
        field_value = 0
        if path_header and isinstance(path_header, VanillaINTPathHeader):
            field_value = path_header.get_field("flow_size")
        else:
            field_value += packet.original_size

        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - flow_size previous hop={field_value}")
        return field_value

    def update_telemetry_in_table(self, packet, key, intermediate_metrics, decision_metrics):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - updating telemetry in table")

        hop_latency = intermediate_metrics["hop_latency"]
        flow_size_current = intermediate_metrics["flow_size_current"]
        flow_size_ph = intermediate_metrics["flow_size_ph"]

        data = {}
        if hop_latency is not None:
            data["hop_latency_emb"] = hop_latency
        if flow_size_current is not None:
            data["flow_size_emb"] = flow_size_current
        if flow_size_ph is not None:
            data["flow_size_ph"] = flow_size_ph

        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - updating data in table")
            logger.debug(f"data={data}")

        self.hash_table.update_buckets(key, data)

    def update_telemetry_in_packet(self, packet, intermediate_metrics, decision_metrics):
        if cfg.DEBUG:
            logger.debug(f"{self.switch} {packet} - updating telemetry in packet")

        hop_latency = intermediate_metrics["hop_latency"]
        hop_loss = intermediate_metrics["hop_loss"]
        hop_jitter = intermediate_metrics["hop_jitter"]
        flow_size_current = intermediate_metrics["flow_size_current"]

        if flow_size_current is not None:
            path_header = packet.headers.get("VanillaINTPathHeader")
            if path_header and isinstance(path_header, VanillaINTPathHeader):
                path_header.set_field("flow_size", flow_size_current)

        per_hop_stack: VanillaINTPerHopStack = packet.headers.get("VanillaINTPerHopStack")
        if per_hop_stack is not None:
            hop_header = per_hop_stack.stack[-1]
            if hop_header.node != self.switch.name:
                logger.warning(f"{self.switch} {packet} - last hop header node mismatch")

            else:
                if hop_latency is not None:
                    hop_header.latency = hop_latency
                if hop_loss is not None:
                    hop_header.loss = hop_loss
                if hop_jitter is not None:
                    hop_header.jitter = hop_jitter

        else:
            logger.warning(f"{self.switch} {packet} - per_hop_stack is None")

    def is_first_hop(self, packet):
        """
        Check if the packet is at the first hop.
        Length of the per-hop stack is used to determine if the packet has reached the first hop.
        It should be 1 if the packet has not visited any other switch.
        """
        per_hop_stack = packet.headers.get("VanillaINTPerHopStack")
        return len(per_hop_stack.stack) == 1
