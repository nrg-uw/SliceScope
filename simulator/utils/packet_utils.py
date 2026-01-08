import logging

import simpy

from simulator.core.flow import Flow
from simulator.telemetry.headers import SlicescopePathHeader
from simulator.core.node import Host
from simulator.core.packet import Packet

logger = logging.getLogger("intsim." + __name__)

def lookup_field_in_packet(packet, field_name):
    """
    Lookup a field in the packet's SlicescopePathHeader.

    Args:
        packet: The packet object to be checked.
        field_name: The name of the field to look up.

    Returns:
        The value of the specified field if found, otherwise None.
    """
    path_header = packet.headers.get("SlicescopePathHeader")

    if path_header and isinstance(path_header, SlicescopePathHeader):
        return path_header.get_field(field_name)  # Returns None if field_name is not found
    else:
        return None


def update_field_in_packet(packet: Packet, field_name, value):
    """
    Update a field in the packet's SlicescopePathHeader.
    If the field does not exist, it will be created.
    Args:
        packet: The packet object to be updated.
        field_name: The name of the field to update.
        value: The new value of the field.
    """
    path_header = packet.remove_header("SlicescopePathHeader")
    if path_header is None:
        path_header = SlicescopePathHeader()
    path_header.set_field(field_name, value)
    packet.add_header(path_header)


def delete_field_in_packet(packet: Packet, field_name):
    """
    Delete a field in the packet's SlicescopePathHeader.
    Args:
        packet: The packet object to be updated.
        field_name: The name of the field to delete.
    """
    path_header = packet.remove_header("SlicescopePathHeader")
    if path_header and isinstance(path_header, SlicescopePathHeader):
        path_header.remove_field(field_name)

    packet.add_header(path_header)


if __name__ == "__main__":
    env = simpy.Environment()
    h1 = Host("h1", env)
    h2 = Host("h2", env)
    f1 = Flow(env, h1, h2, lambda: 1000, lambda: 0.1)
    packet = Packet(1, f1, h1, h2, 1000)
    print(f"Creating a new packet: {packet}")
    packet.show()
    print(f"Size: {packet.size} bytes")

    print("Looking up a field in the packet before adding it")
    flow_size = lookup_field_in_packet(packet, "flow_size")
    print(f"flow_size: {flow_size}")

    print("Adding a path header")
    path_header = SlicescopePathHeader()
    path_header.set_field("flow_size", 100)
    path_header.set_field("latency", 10)
    packet.add_header(path_header)
    packet.show()
    print(f"Size: {packet.size} bytes")

    print("Looking up a field in the packet after adding it")
    flow_size = lookup_field_in_packet(packet, "flow_size")
    print(f"flow_size: {flow_size}")

    print("Looking up another field in the packet after adding it")
    latency = lookup_field_in_packet(packet, "latency")
    print(f"latency: {latency}")

    print("Looking up a field that does not exist in the packet")
    jitter = lookup_field_in_packet(packet, "jitter")
    print(f"jitter: {jitter}")

    # print("Adding a new field to the packet")
    # update_field_in_packet(packet, "jitter", 5)
    # jitter = lookup_field_in_packet(packet, "jitter")
    # print(f"jitter: {jitter}")
    # print(f"Packet size: {packet.size} bytes")

    # print("Creating a new packet")
    # packet2 = Packet(2, f1, h1, h2, 1000)
    # packet2.show()
    # flow_size = lookup_field_in_packet(packet2, "flow_size")
    # print(f"flow_size: {flow_size}")
    # print(f"Packet size: {packet2.size} bytes")

    # print("Updating a field in the packet")
    # update_field_in_packet(packet2, "flow_size", 200)
    # packet2.show()
    # print(f"Packet size: {packet2.size} bytes")

    # print("Looking up the updated field in the packet")
    # flow_size = lookup_field_in_packet(packet2, "flow_size")
    # print(f"flow_size: {flow_size}")

    # print("Deleting a field in the packet")
    # delete_field_in_packet(packet2, "flow_size")
    # packet2.show()
    # print(f"Packet size: {packet2.size} bytes")
