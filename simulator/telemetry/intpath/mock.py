"""
Mock classes for Flow and Packet.

These mock classes provide simplified versions of the Flow and Packet classes for use with INT,
allowing easier testing and integration without relying on the full implementation.
"""

from simulator.core.packet import Packet
from simulator.core.flow import Flow
from .processor import INTEgressProcessor, INTPathIngressProcessor
from simulator.telemetry.headers import SlicescopeShimHeader, SlicescopeHopStack, SlicescopePathHeader
import copy
import logging
import simulator.config as cfg

logger = logging.getLogger(__name__)


class MockFlow:
    def __init__(self, flow: Flow):
        self.id = flow.id
        self.name = flow.name
        self.src = flow.src
        self.dst = flow.dst
        self.tags = flow.tags

    def __repr__(self):
        return f"Mock({self.name})"

    def get_flowkey(self):
        return self.name


class MockPacket:
    """
    A mock packet object for use with MockINTProcessor.

    This simplified version of Packet excludes SimPy generators and other complexities,
    focusing instead on essential attributes and methods needed for testing.
    """

    def __init__(self, packet: Packet):
        self.id = packet.id
        self.flow = MockFlow(packet.flow)
        self.src = packet.src
        self.dst = packet.dst
        self.size = packet.size
        self.original_size = packet.original_size
        self.name = packet.name
        self.last_hop = packet.last_hop
        self.header_size = 0  # Running total of the header sizes

        # use deepcopy to avoid modifying the original packet
        # when adding/removing headers and tags to the mock packet
        self.headers = copy.deepcopy(packet.headers)
        self.tags = copy.deepcopy(packet.tags)

    def __repr__(self):
        return f"Mock({self.name})"

    def update_size(self):
        """
        Update the size of the packet by summing the original size and header sizes.
        """
        self.size = self.original_size + self.header_size

    def add_header(self, header):
        """
        Add a header to the packet and update its size.
        """
        self.headers[header.__class__.__name__] = header
        self.header_size += header.get_size()
        self.update_size()

    def remove_header(self, header_name):
        """
        Remove a header from the packet by name, update the size, and return the removed header.
        """
        if header_name in self.headers:
            header = self.headers[header_name]
            self.header_size -= header.get_size()
            del self.headers[header_name]
            self.update_size()
            return header
        return None

    def add_tag(self, name, value):
        """
        Add a tag to the packet.
        """
        self.tags[name] = value

    def remove_tag(self, name):
        """
        Remove a tag from the packet by name.
        """
        self.tags.pop(name, None)

    def update_path_stack(self, stack):
        path_header = self.headers.get("SlicescopePathHeader", None)
        if path_header and isinstance(path_header, SlicescopePathHeader):
            self.header_size -= path_header.get_size()
            path_header.update_stack(stack)
            self.headers["SlicescopePathHeader"] = path_header
            self.header_size += path_header.get_size()
            self.update_size()

    def show(self):
        if cfg.DEBUG:
            hop_stack_header = self.headers.get("SlicescopeHopStack", None)
            nodes = [hop.node for hop in hop_stack_header.stack]
            path_header = self.headers.get("SlicescopePathHeader", None)
            path_header_items = ", ".join(f"{k}={v:.2f}" for k, v in path_header.stack.items())
            parts = []
            if nodes:
                parts.append(f"path=[{', '.join(nodes)}]")
            if path_header_items:
                parts.append(f"path_items={{{path_header_items}}}")
            logger.debug(f"{self.name}([{', '.join(parts)}])")

    def has_telemetry_field(self, field_name):
        path_header = self.headers.get("SlicescopePathHeader", None)
        if path_header and isinstance(path_header, SlicescopePathHeader):
            return field_name in path_header.stack


class MockINTIngressProcessor(INTPathIngressProcessor):
    def __init__(self, switch):
        super().__init__(switch)

    def process(self, packet, **kwargs):
        mock_packet = self.get_mock_packet(packet)
        super().process(mock_packet, **kwargs)

    def get_mock_packet(self, packet: Packet) -> MockPacket:
        """
        Retrieve or create a MockPacket for the given Packet.
        """
        mock_packet = packet.tags.get("mock_packet")
        if not mock_packet:
            mock_packet = MockPacket(packet)
            packet.add_tag("mock_packet", mock_packet)
        return mock_packet


class MockINTEgressProcessor(INTEgressProcessor):
    def __init__(self, switch, w=50, d=10, key_generation_strategy=None):
        super().__init__(switch, w, d, key_generation_strategy)

    def process(self, packet: Packet, **kwargs):
        """
        Process a packet by converting it to a MockPacket and calling the parent process method.
        """
        mock_packet = self.get_mock_packet(packet)
        super().process(mock_packet, **kwargs)

    def get_mock_packet(self, packet: Packet) -> MockPacket:
        """
        Retrieve or create a MockPacket for the given Packet.
        """
        mock_packet = packet.tags.get("mock_packet")
        if not mock_packet:
            raise ValueError(f"MockPacket not found for {packet}. Possibly missing MockINTIngressProcessor?")
        return mock_packet
