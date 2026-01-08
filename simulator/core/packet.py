import logging
import simpy
import simulator.config as cfg

logger = logging.getLogger("intsim." + __name__)


class Packet:
    def __init__(self, id, flow, src, dst, size):
        self.id = id
        self.flow = flow
        self.src = src
        self.dst = dst
        self.size = size
        self.original_size = size  # before adding INT headers
        self.name = f"{flow.name}-p{id}"
        self.last_hop = None
        self.headers = {}
        self.tags = {}
        self.header_size = 0  # Running total of the header sizes

    def __repr__(self):
        return f"{self.name}"

    def update_size(self):
        """
        Update the size of the packet.
        The size of the packet is the sum of the original size of the packet and the size of all headers.
        """
        self.size = self.original_size + self.header_size

    def add_header(self, header):
        """Add a header to the packet."""
        self.headers[header.__class__.__name__] = header
        self.header_size += header.get_size()
        self.update_size()

    def remove_header(self, header_name):
        """Remove a header from the packet."""
        if header_name in self.headers:
            header = self.headers[header_name]
            self.header_size -= header.get_size()
            del self.headers[header_name]
            self.update_size()
            return header
        return None

    def add_tag(self, name, value):
        """Add a tag to the packet."""
        self.tags[name] = value

    def remove_tag(self, name):
        """Remove a tag from the packet."""
        if name in self.tags:
            del self.tags[name]

    def update_path_stack(self, stack):
        path_header = self.headers.get("SlicescopePathHeader", None)
        if path_header:
            current_size = path_header.get_size()
            path_header.update_stack(stack)
            new_size = path_header.get_size()
            self.header_size += new_size - current_size
            self.headers["SlicescopePathHeader"] = path_header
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
        if path_header:
            return field_name in path_header.stack


if __name__ == "__main__":
    from .node import Host
    from .flow import Flow
    from simulator.telemetry.headers import SlicescopePathHeader, SlicescopeHopStack, SlicescopeHopHeader, SlicescopeShimHeader

    logger = logging.getLogger("intsim." + __name__)
    from simulator.utils.log_utils import setup_logger

    setup_logger(level=logging.DEBUG, console=True)

    env = simpy.Environment()
    h1 = Host("h1", env)
    h2 = Host("h2", env)
    f1 = Flow(env, h1, h2, lambda: 1000, lambda: 0.1)
    packet = Packet(1, f1, h1, h2, 1000)
    logger.info(f"Creating a new packet: {packet}")
    logger.debug(f"Size: {packet.size} bytes")

    shim_header = SlicescopeShimHeader()
    shim_header.set_bit(3)  # Set the 4th bit

    per_hop_stack = SlicescopeHopStack()
    hop_header = SlicescopeHopHeader()
    hop_header.node = "s1"
    hop_header.high_delay = 1
    per_hop_stack.stack.append(hop_header)
    hop_header = SlicescopeHopHeader()
    hop_header.node = "s2"
    per_hop_stack.stack.append(hop_header)
    path_header = SlicescopePathHeader()
    path_header.set_field("flow_size", 100)
    path_header.set_field("latency", 10)

    logger.info("Adding headers to the packet")

    logger.info("Adding a shim header")
    packet.add_header(shim_header)
    packet.show()
    logger.info(f"Size: {packet.size} bytes")

    logger.info("Adding a per-hop stack")
    packet.add_header(per_hop_stack)
    packet.show()
    logger.info(f"Size: {packet.size} bytes")

    logger.info("Adding a path header")
    packet.add_header(path_header)
    packet.show()
    logger.info(f"Size: {packet.size} bytes")

    logger.info("Adding a new per-hop header")
    hop_header = SlicescopeHopHeader()
    hop_header.node = "s3"
    hop_header.high_delay = 1
    per_hop_stack = packet.remove_header("SlicescopeHopStack")
    if per_hop_stack:
        per_hop_stack.stack.append(hop_header)
        packet.add_header(per_hop_stack)
        packet.show()

    logger.info(f"Size: {packet.size} bytes")

    logger.info("Modifying the path header. Adding latency and jitter fields")
    path_header = packet.remove_header("SlicescopePathHeader")
    if path_header:
        path_header.set_field("latency", 20)
        path_header.set_field("jitter", 5)
        path_header.set_field("flow_size", 200)
        shim_header.set_bit(1)
        packet.add_header(path_header)

    packet.show()
    logger.info(f"Size: {packet.size} bytes")

    logger.info("Removing the latency field from the path header")
    path_header = packet.remove_header("SlicescopePathHeader")
    if path_header:
        path_header.remove_field("latency")
        packet.add_header(path_header)

    packet.show()
    logger.info(f"Size: {packet.size} bytes")

    logger.info("Removing the per-hop stack")
    packet.remove_header("SlicescopeHopStack")
    packet.show()
    logger.info(f"Size: {packet.size} bytes")

    logger.info("Updating existing fields in the path header. Packet size should remain the same")
    path_header = packet.remove_header("SlicescopePathHeader")
    if path_header:
        path_header.set_field("jitter", 10)
        packet.add_header(path_header)

    packet.show()
    logger.info(f"Size: {packet.size} bytes")

    logger.info("Looking for a telemetry field in the path header")
    logger.info(f"Packet has latency field: {packet.has_telemetry_field('latency')}")
    logger.info(f"Packet has jitter field: {packet.has_telemetry_field('jitter')}")
