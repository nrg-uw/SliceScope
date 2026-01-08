#!/usr/bin/env python3
import sys
import io
import logging
import argparse
from scapy.all import Packet, Ether, IP, UDP, bind_layers, rdpcap, sniff, get_if_list
from scapy.fields import BitField
from pprint import pformat
from collections import defaultdict
import pickle
import time

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger()

# INT Report structure
# [Eth][IP][UDP][SLICESCOPE REPORT HDR] [[ETH][IP][UDP/TCP][SLICESCOPE SHIM][INT DATA]]


class SlicescopeReport(Packet):
    name = "SliceScope Report Header"
    fields_desc = [
        BitField("length_bytes", 0, 8),
        BitField("seq_no", 0, 32),
        BitField("timestamp", 0, 48),
    ]


class SlicescopeShim(Packet):
    name = "SliceScope Shim Header"
    fields_desc = [
        BitField("dscp", 0, 6),
        BitField("_pad1", 0, 2),
        BitField("hop_count", 0, 8),
        BitField("total_length_bytes", 0, 16),
        BitField("bitmap", 0, 8),
    ]


class SlicescopePerHopMetadata(Packet):
    name = "SliceScope Per Hop MetaData"
    fields_desc = [
        BitField("node_id", 0, 16),
        BitField("high_delay", 0, 1),
        BitField("high_loss", 0, 1),
        BitField("high_jitter", 0, 1),
        BitField("_pad", 0, 5),
    ]


class HopMetadata:
    def __init__(self):
        self.node_id = None
        self.high_delay = None
        self.high_loss = None
        self.high_jitter = None
        self._pad = None

    @staticmethod
    def from_bytes(data):
        """Create HopMetadata from bytes"""
        hop = HopMetadata()
        d = io.BytesIO(data)

        hop.node_id = int.from_bytes(d.read(2), byteorder="big")
        # Read the next byte
        next_byte = int.from_bytes(d.read(1), byteorder="big")

        # Extract the bits for high_delay, high_loss, and high_jitter
        hop.high_delay = (next_byte >> 7) & 0x01
        hop.high_loss = (next_byte >> 6) & 0x01
        hop.high_jitter = (next_byte >> 5) & 0x01

        # The remaining bits can be skipped or processed as necessary
        # Here, we skip the remaining 5 bits
        return hop

    def __str__(self):
        return pformat(vars(self), indent=4, width=1)


class IntermediateMetadata:
    def __init__(self):
        self.flow_size = None

    @staticmethod
    def from_bytes(data, bitmap):
        intermediate_metadata = IntermediateMetadata()
        intermediate_metadata_len_bytes = 0

        d = io.BytesIO(data)

        if bitmap & FLOW_SIZE_BIT:
            intermediate_metadata.flow_size = int.from_bytes(d.read(4), byteorder="big")
            intermediate_metadata_len_bytes += 4

        return intermediate_metadata, intermediate_metadata_len_bytes

    def __str__(self):
        return pformat(vars(self), indent=4, width=1)


FLOW_SIZE_BIT = 0b00010000
E2E_LATENCY_BIT = 0b00001000
E2E_LOSS_BIT = 0b00000100
E2E_JITTER_BIT = 0b00000010
E2E_BANDWIDTH_BIT = 0b00000001


def twos_complement(value, bit_length):
    """Convert a 2's complement value to its actual integer representation."""
    if value & (1 << (bit_length - 1)):
        # If sign bit is set, compute negative value
        value -= 1 << bit_length
    return value


flow_size_dict = defaultdict(float)  # flow_size_dict = {flow_id: flow_size}
timestamp_dict = defaultdict(float)  # timestamp_dict = {flow_id: timestamp}

latency_last_received = defaultdict(float)
latency_timeline = defaultdict(list)


class PathMetadata:
    def __init__(self):
        self.e2e_latency = None
        self.e2e_loss = None
        self.e2e_jitter = None
        self.e2e_bandwidth = None

    @staticmethod
    def from_bytes(data, bitmap, key):
        """Create HopMetadata from bytes"""
        path = PathMetadata()
        d = io.BytesIO(data)

        if bitmap & E2E_LATENCY_BIT:
            path.e2e_latency = int.from_bytes(d.read(4), byteorder="big")
            latency_last_received[key] = path.e2e_latency  # update last received
        else:
            path.e2e_latency = latency_last_received.get(key, 0)  # infer missing
        if bitmap & E2E_LOSS_BIT:
            path.e2e_loss = int.from_bytes(d.read(4), byteorder="big")
        if bitmap & E2E_JITTER_BIT:
            e2e_jitter_raw = int.from_bytes(d.read(4), byteorder="big")
            path.e2e_jitter = abs(twos_complement(e2e_jitter_raw, 32))
        if bitmap & E2E_BANDWIDTH_BIT:
            path.e2e_bandwidth = int.from_bytes(d.read(4), byteorder="big")

        return path

    def __str__(self):
        return pformat(vars(self), indent=4, width=1)


bind_layers(UDP, SlicescopeReport, dport=4567)
bind_layers(SlicescopeReport, Ether)
bind_layers(Ether, IP)
bind_layers(IP, UDP)
bind_layers(UDP, SlicescopeShim)


def parse_per_hop_metadata(shim):
    hop_count = shim.hop_count
    hop_metadata_len_bytes = hop_count * len(SlicescopePerHopMetadata())
    metadata = shim.load[:hop_metadata_len_bytes]  # raw is in bytes
    hop_metadata = []
    for i in range(hop_count):
        start = i * len(SlicescopePerHopMetadata())
        end = start + len(SlicescopePerHopMetadata())
        hop_data = metadata[start:end]
        hop = HopMetadata.from_bytes(hop_data)
        hop_metadata.append(hop)

    return hop_metadata, hop_count, hop_metadata_len_bytes


def parse_intermediate_metadata(shim, skip_bits):
    metadata = shim.load[skip_bits:]
    intermediate_metadata, intermediate_metadata_len_bytes = IntermediateMetadata.from_bytes(metadata, shim.bitmap)
    return intermediate_metadata, intermediate_metadata_len_bytes


def parse_path_wise_metadata(shim, skip_bits, key):
    metadata = shim.load[skip_bits:]
    path_metadata = PathMetadata.from_bytes(metadata, shim.bitmap, key)
    return path_metadata


IP_HEADER_LEN = 20  # bytes
UDP_HEADER_LEN = 8  # bytes


def calculate_bandwidth(flow_size, timestamp):
    """Calculate the bandwidth based on the flow size and timestamp."""
    global flow_size_dict, timestamp_dict
    flow_id = 1  # Assume flow_id is 1 for now

    timestamp_last = timestamp_dict.get(flow_id, 0)
    flow_size_last = flow_size_dict.get(flow_id, 0)

    timestamp_dict[flow_id] = timestamp
    flow_size_dict[flow_id] = flow_size

    delta_flow_size = flow_size - flow_size_last  # bytes
    delta_time = (timestamp - timestamp_last) / 1e9  # seconds
    logger.info(f"Delta Flow Size: {delta_flow_size} bytes")
    logger.info(f"Delta Time: {delta_time} seconds")

    bandwidth = (delta_flow_size * 8) / delta_time  # Mbps
    return bandwidth


# For now, use UDP source port
# Alternatively may use TEID or SNSSAI if available
sport_to_slice_map = {8001: "slice1", 8002: "slice2", 8003: "slice3"}


def compute_key(pkt, hop_metadata):
    """For now, assume single path"""
    intpkt = pkt[SlicescopeReport]
    sport = intpkt.sport
    path = [hop.node_id for hop in hop_metadata]
    slice_name = sport_to_slice_map.get(sport, "unknown")
    # print(f"Source port: {sport}")
    # print(f"Mapped slice: {slice_name}")
    return slice_name


def handle_pkt(pkt, show_packet):
    """Handle incoming packets and process telemetry reports."""
    if UDP in pkt and pkt[UDP].dport == 4567:
        logger.info("********* Receiving Telemetry Report ********")

        if show_packet:
            logger.info(pkt.show())

        pkt[SlicescopeShim].show()

        hop_metadata, hop_count, hop_metadata_len_bytes = parse_per_hop_metadata(pkt[SlicescopeShim])

        logger.info("********* Per-hop metadata ********")
        for i, hop in enumerate(hop_metadata):
            logger.info(
                f"Hop {i+1}: Switch ID={hop.node_id}, High Delay={hop.high_delay}, High Loss={hop.high_loss}, High Jitter={hop.high_jitter}"
            )

        logger.info("******** Computing key ************")
        key = compute_key(pkt, hop_metadata)
        logger.info(f"Slice: {key}")

        logger.info("********* Intermediate metadata ********")
        intermediate_metadata, intermediate_metadata_len_bytes = parse_intermediate_metadata(
            pkt[SlicescopeShim], hop_metadata_len_bytes
        )
        logger.info(f"Flow Size: {intermediate_metadata.flow_size} bytes")

        bandwidth = 0
        if intermediate_metadata.flow_size:
            bandwidth = calculate_bandwidth(intermediate_metadata.flow_size, pkt[SlicescopeReport].timestamp)

        logger.info("********* Path-wise metadata ********")
        path_metadata = parse_path_wise_metadata(
            pkt[SlicescopeShim], hop_metadata_len_bytes + intermediate_metadata_len_bytes, key
        )

        loss_percent = (path_metadata.e2e_loss / (intermediate_metadata.flow_size + path_metadata.e2e_loss)) * 100
        logger.info(f"End-to-end Latency: {path_metadata.e2e_latency} ns")
        logger.info(f"End-to-end Loss: {loss_percent:.2f} % ({path_metadata.e2e_loss} bytes)")
        logger.info(f"End-to-end Jitter: {path_metadata.e2e_jitter} ns")
        logger.info(f"End-to-end Bandwidth: {bandwidth} bps")

        time_now = time.time()
        latency_timeline[key].append((time_now, path_metadata.e2e_latency))


def get_iface():
    """Get the appropriate network interface."""
    ifs = get_if_list()
    iface = next((i for i in ifs if "eth2" in i), None)
    if not iface:
        logger.error("Cannot find eth2 interface")
        sys.exit(1)
    return iface



def main():
    """Main function to start sniffing on the network interface."""
    parser = argparse.ArgumentParser(description="Process telemetry reports.")
    parser.add_argument("--show-packet", action="store_true", help="Show packet details")
    args = parser.parse_args()

    try:
        
        iface = get_iface()
        logger.info(f"Sniffing on {iface}")
        sys.stdout.flush()
        sniff(iface=iface, prn=lambda x: handle_pkt(x, args.show_packet))
    except KeyboardInterrupt:
        logger.info("Interrupted by user. Exiting ...")
    
        # Print latency timelines
        logger.info("********* Latency Timelines ********")
        for slice_name, latencies in latency_timeline.items():
            logger.info(f"Slice {slice_name}: {latencies}")



if __name__ == "__main__":
    main()
