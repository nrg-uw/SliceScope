import logging
import simpy

from simulator.core.scheduler import WRRScheduler, SimpleScheduler
import simulator.config as cfg
import simulator.utils.format_utils as fmt

logger = logging.getLogger("intsim." + __name__)


class Port:
    def __init__(self, env, node, port_number, buffer_size_bytes=cfg.PORT_BUFFER_SIZE):
        self.env = env
        self.node = node
        self.port_number = port_number
        self.buffer_size_bytes = buffer_size_bytes
        self.priorities = ["high", "medium", "low"]
        self.name = f"{node.name}.{port_number}"
        self.queue_packets = 0
        self.queue_size = 0.0  # in bytes
        self.queue_delay = 0.0  # in seconds
        self.action = self.env.process(self.run())
        self.scheduler = WRRScheduler(env, self)

    def set_link(self, link):
        """
        Set the link associated with this port.
        It is an uni-directional link from this port to the other port.
        The reverse link is set in the other port.
        """
        self.link = link

    def put(self, packet):
        """Send a packet to the port"""
        self.scheduler.put(packet)

    def get(self):
        """Receive a packet from the port store"""
        return self.env.process(self.scheduler.get())

    def run(self):
        while True:
            packet = yield self.get()  # blocks if the queue is empty
            priority = packet.tags.get("priority", "low")  # default to low priority
            if cfg.DEBUG:
                logger.debug(f"{self} {packet} ({priority} priority) - dequed and started processing")

            # only simulate delays for switches
            if self.node.name.startswith("s"):

                # if these packet are only used for introducing congestion, don't propagate them further
                if packet.tags.get("drop_after_congestion"):
                    continue

                # Apply egress processing
                for processor in self.node.egress_processors:
                    processor.process(packet, port=self)

            if self.node.name.startswith("s"):
                yield self.env.process(self.simulate_transmission_delay(packet))
            self.put_on_the_wire(packet)

    def calculate_queue_stats(self, packet):
        """
        Calculate the queue size and queuing delay for the packet.
        Queuing delay is the time taken for packets in front of this packet to be transmitted.
        Args:
            packet (Packet): Packet being processed.
        """
        priority = packet.tags.get("priority", "low")  # default to low priority
        queue_packets = self.scheduler.get_queue_packets(priority=priority)
        queue_size = self.scheduler.get_queue_size(priority=priority)
        bandwidth = self.link.bandwidth
        queuing_delay = (queue_size * 8 / bandwidth) if bandwidth > 0 else float("inf")

        if cfg.DEBUG:
            logger.debug(
                f"{self} {packet} - queue size ({priority}): {queue_packets} packets, "
                f"{fmt.format_bytes(queue_size)}, queue delay: {fmt.format_seconds(queuing_delay)}"
            )

        return queue_packets, queue_size, queuing_delay

    def enqueue(self, packet):
        """
        Enqueue a packet in the output port queue.
        If the queue is full, drop the packet.
        Args:
            packet (Packet): Packet to be enqueued.
        """
        queue_packets, queue_size_bytes, queue_delay = self.calculate_queue_stats(packet)

        if queue_size_bytes < self.buffer_size_bytes:
            if cfg.DEBUG:
                logger.debug(f"{self} {packet} - enqueuing ")
            self.put(packet)

        else:
            self.node.packets_dropped += 1
            if cfg.DEBUG:
                logger.debug(f"{self} {packet} - packet dropped due to queue overflow")

    def simulate_transmission_delay(self, packet, enabled=True):
        """
        Simulate the transmission delay for the packet.
        Transmission delay is the time taken to transmit the packet on the link.
        Args:
            packet (Packet): Packet being transmitted.
        """

        if not enabled:
            return

        if cfg.DEBUG:
            logger.debug(f"{self} {packet} - simulating transmission delay")
        packet_size_with_header = packet.size + cfg.TOTAL_HEADER_SIZE
        packet_size_bits = packet_size_with_header * 8  # bytes to bits
        bandwidth = self.link.bandwidth
        # print(f"Port {self.name} - packet size: {packet_size_bits} bits, bandwidth: {bandwidth / 1e9} Gbps")
        transmission_delay = packet_size_bits / bandwidth if bandwidth > 0 else 0
        yield self.env.timeout(transmission_delay)

        if cfg.DEBUG:
            logger.debug(f"{self} {packet} - transmission delay: {fmt.format_seconds(transmission_delay)}")

    def put_on_the_wire(self, packet):
        """
        Transmit a packet on the link.
        """
        self.node.bytes_transmitted += packet.size
        if cfg.DEBUG:
            logger.debug(f"{self} {packet} - transmitted to {self.link}")
        self.link.put(packet)

    def __repr__(self):
        return f"{self.name}"
