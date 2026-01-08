import os
import sys
import logging
from bfrt_grpc.client import BfruntimeReadWriteRpcException

logging.basicConfig(level=logging.INFO)

current_dir = os.path.dirname(os.path.abspath(__file__))
controller_dir = os.path.join(current_dir, "../../")
sys.path.append(controller_dir)

from bfrt_controller.controller import Controller

def setup_ports(c: Controller):
    logging.info("Setting up ports")
    ports = [
        # (front panel port, lane, speed, FEC string, autoneg)
        (14, 0, 10, "none", "disable"),  # fiber, cn118
        (14, 1, 10, "none", "disable"),  # fiber, cn203
        (33, 0, 10, "none", "disable"),  # fiber, hpc3
        (33, 2, 10, "none", "enable"),   # internal, cpuport1
        (33, 3, 10, "none", "enable"),   # internal, cpuport2
        (15, 0, 100, "none", "enable"),  # DAC, loop1
        (16, 0, 100, "none", "enable"),  # DAC, loop1
        (17, 0, 40, "none", "enable"),   # DAC, loop2
        (18, 0, 40, "none", "enable"),   # DAC, loop2
        (19, 0, 100, "none", "disable"),  # fiber, loop3
        (20, 0, 100, "none", "disable"),  # fiber, loop3
        (21, 0, 100, "none", "disable"),  # fiber, loop4
        (22, 0, 100, "none", "disable")   # fiber, loop4
    ]

    c.port_manager.add_ports(port_list=ports)

def configure_multicast(c: Controller, port_list):
    logging.info(f"Configuring multicast for ports: {port_list}")
    
    multicast_config = {}  # {ingress_port: (mc_grp_id, [egress_ports])}
    mc_grp_id = 1
    for ingress_port in port_list:
        other_ports = [port for port in port_list if port != ingress_port]
        multicast_config[ingress_port] = (mc_grp_id, other_ports)
        mc_grp_id += 1

    broadcast_table_entries = []
    for ingress_port, (mc_grp_id, egress_ports) in multicast_config.items():
        broadcast_table_entries.append(([("ig_intr_md.ingress_port", ingress_port)], "Ingress.Dmac.set_mcast_grp", [("mcast_grp", mc_grp_id)]))

    try:
        logging.info("Programming broadcast_table")
        c.program_table(table_name="Ingress.Dmac.broadcast_table", entries=broadcast_table_entries)
    except BfruntimeReadWriteRpcException as e:
        logging.error(f"Error while programming broadcast_table: {e}")

    try:
        logging.info("Programming multicast nodes and groups")
        for mc_grp_id, egress_ports in multicast_config.values():
            c.add_multicast_node(mc_node_id=mc_grp_id, port_list=egress_ports)
            c.add_multicast_group(mc_grp_id, mc_grp_id)
    except BfruntimeReadWriteRpcException as e:
        logging.error(f"Error while programming multicast nodes and groups: {e}")

def mac_to_byte_array(mac_str):
    return bytearray(int(b, 16) for b in mac_str.split(':'))

def ip_to_byte_array(ip_str):
    return bytearray(int(b) for b in ip_str.split('.'))

if __name__ == "__main__":
    c = Controller()
    setup_ports(c)

    table_names = [
        "Ingress.Dmac.broadcast_table", 
        "Ingress.Forward.ipv4_host_table",
        "Ingress.Forward.switch_id_table",
        "Ingress.IntSourceSink.int_source_table",
        "Ingress.IntSourceSink.int_sink_table",
        "Ingress.IntSource.int_source_table",
        "Egress.SlicescopeControl.int_transit_per_hop_table",
        "Egress.SlicescopeControl.int_transit_path_wise_table",
        "Egress.IntSink.int_sink_table",
        "Egress.IntReport.int_report_table"
    ]
    c.setup_tables(table_names)

    dev_port_list = [16, 17, 64, 66, 67]
    configure_multicast(c, dev_port_list)

    switch_id_table_entries = [
        ([("ig_intr_md.ingress_port", 66)], "Ingress.Forward.set_switch_id", [("switch_id", 1)]),
        ([("ig_intr_md.ingress_port", 4)],  "Ingress.Forward.set_switch_id", [("switch_id", 1)]),
        ([("ig_intr_md.ingress_port", 8)],  "Ingress.Forward.set_switch_id", [("switch_id", 1)]),

        ([("ig_intr_md.ingress_port", 12)], "Ingress.Forward.set_switch_id", [("switch_id", 2)]),
        ([("ig_intr_md.ingress_port", 44)], "Ingress.Forward.set_switch_id", [("switch_id", 2)]),

        ([("ig_intr_md.ingress_port", 0)],  "Ingress.Forward.set_switch_id", [("switch_id", 3)]),
        ([("ig_intr_md.ingress_port", 28)], "Ingress.Forward.set_switch_id", [("switch_id", 3)]),

        ([("ig_intr_md.ingress_port", 20)], "Ingress.Forward.set_switch_id", [("switch_id", 4)]),
        ([("ig_intr_md.ingress_port", 36)], "Ingress.Forward.set_switch_id", [("switch_id", 4)]),
        ([("ig_intr_md.ingress_port", 67)], "Ingress.Forward.set_switch_id", [("switch_id", 4)]) 
    ]

    logging.info("Programming switch_id_table")
    c.program_table(table_name="Ingress.Forward.switch_id_table", entries=switch_id_table_entries)

    c.add_annotation("Ingress.Forward.ipv4_host_table", "hdr.ipv4.dst_addr", "ipv4")
    ipv4_host_table_entries = [

        # switch 1
        ([("ig_intr_md.ingress_port", 66), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 4)]),
        ([("ig_intr_md.ingress_port", 4), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 4)]),
        ([("ig_intr_md.ingress_port", 8), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 4)]),

        # switch 2
        ([("ig_intr_md.ingress_port", 12), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 44)]),
        ([("ig_intr_md.ingress_port", 44), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 44)]),

        # switch 4
        ([("ig_intr_md.ingress_port", 20), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 67)]),
        ([("ig_intr_md.ingress_port", 36), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 67)]),
        ([("ig_intr_md.ingress_port", 67), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.Forward.send", [("port", 67)]),


        # switch 4
        ([("ig_intr_md.ingress_port", 20), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 36)]),
        ([("ig_intr_md.ingress_port", 36), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 36)]),
        ([("ig_intr_md.ingress_port", 67), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 36)]),

        # switch 2
        ([("ig_intr_md.ingress_port", 12), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 12)]),
        ([("ig_intr_md.ingress_port", 44), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 12)]),

        # switch 1
        ([("ig_intr_md.ingress_port", 66), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 66)]),
        ([("ig_intr_md.ingress_port", 4), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 66)]),
        ([("ig_intr_md.ingress_port", 8), ("hdr.ipv4.dst_addr", "192.168.44.101")], "Ingress.Forward.send", [("port", 66)]),
    ]

    logging.info("Programming ipv4_host_table")
    c.program_table(table_name="Ingress.Forward.ipv4_host_table", entries=ipv4_host_table_entries)

    int_source_table_entries = [
        ([("ig_intr_md.ingress_port", 66)], "Ingress.IntSourceSink.set_source", [])
    ]

    logging.info("Programming int_source_table")
    c.program_table(table_name="Ingress.IntSourceSink.int_source_table", entries=int_source_table_entries)

    int_sink_table_entries = [
        # entries which evaulate to ucast_egress_port = 67 in forward table
        # using match directly to save stages
        # essentially sets ucast_egress_port = 67 as sink
        ([("ig_intr_md.ingress_port", 20), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.IntSourceSink.set_sink", []),
        ([("ig_intr_md.ingress_port", 36), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.IntSourceSink.set_sink", []),
        ([("ig_intr_md.ingress_port", 67), ("hdr.ipv4.dst_addr", "192.168.44.102")], "Ingress.IntSourceSink.set_sink", [])
    ]

    c.add_annotation("Ingress.IntSourceSink.int_sink_table", "hdr.ipv4.dst_addr", "ipv4")  
    logging.info("Programming int_sink_table")
    c.program_table(table_name="Ingress.IntSourceSink.int_sink_table", entries=int_sink_table_entries)

    c.add_annotation("Ingress.IntSource.int_source_table", "hdr.ipv4.dst_addr", "ipv4")
    c.add_annotation("Ingress.IntSource.int_source_table", "hdr.ipv4.src_addr", "ipv4")
    int_source_table_entries = [
        (
            [
            ("ig_intr_md.ingress_port", 66),
            ("hdr.ipv4.src_addr", "192.168.44.101"), 
            ("hdr.ipv4.dst_addr", "192.168.44.102"),
            ("meta.bridged_meta.src_port", 8001),
            ("meta.bridged_meta.dst_port", 8002)
            ], 
            "Ingress.IntSource.add_int_header", []
        ),
        (
            [
            ("ig_intr_md.ingress_port", 66),
            ("hdr.ipv4.src_addr", "192.168.44.101"), 
            ("hdr.ipv4.dst_addr", "192.168.44.102"),
            ("meta.bridged_meta.src_port", 8002),
            ("meta.bridged_meta.dst_port", 8002)
            ], 
            "Ingress.IntSource.add_int_header", []
        ),
        (
            [
            ("ig_intr_md.ingress_port", 66),
            ("hdr.ipv4.src_addr", "192.168.44.101"), 
            ("hdr.ipv4.dst_addr", "192.168.44.102"),
            ("meta.bridged_meta.src_port", 8003),
            ("meta.bridged_meta.dst_port", 8002)
            ], 
            "Ingress.IntSource.add_int_header", []
        ),
    ]

    logging.info("Programming int_source_table")
    c.program_table(table_name="Ingress.IntSource.int_source_table", entries=int_source_table_entries)

    int_transit_per_hop_table_entries = [
        ([("meta.bridged_meta.switch_id", 1), ("meta.bridged_meta.pkt_type", 1), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_per_hop_metadata", []),
        ([("meta.bridged_meta.switch_id", 2), ("meta.bridged_meta.pkt_type", 1), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_per_hop_metadata", []),
        # ([("meta.bridged_meta.switch_id", 4), ("meta.bridged_meta.pkt_type", 1), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_per_hop_metadata", []),
        ([("meta.bridged_meta.switch_id", 4), ("meta.bridged_meta.pkt_type", 2), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_per_hop_metadata", []),
    ]

    logging.info("Programming int_transit_per_hop_table")
    c.program_table(table_name="Egress.SlicescopeControl.int_transit_per_hop_table", entries=int_transit_per_hop_table_entries)

    int_transit_path_wise_table_entries = [
        ([("meta.bridged_meta.switch_id", 1), ("meta.bridged_meta.pkt_type", 1), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_path_wise_metadata", []),
        ([("meta.bridged_meta.switch_id", 2), ("meta.bridged_meta.pkt_type", 1), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_path_wise_metadata", []),
        # ([("meta.bridged_meta.switch_id", 4), ("meta.bridged_meta.pkt_type", 1), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_path_wise_metadata", []),
        ([("meta.bridged_meta.switch_id", 4), ("meta.bridged_meta.pkt_type", 2), ("hdr.ipv4.dscp", 0x18)], "Egress.SlicescopeControl.add_int_path_wise_metadata", []),
    ]

    logging.info("Programming int_transit_path_wise_table")
    c.program_table(table_name="Egress.SlicescopeControl.int_transit_path_wise_table", entries=int_transit_path_wise_table_entries)

    c.add_annotation("Egress.IntSink.int_sink_table", "hdr.ipv4.dst_addr", "ipv4")
    c.add_annotation("Egress.IntSink.int_sink_table", "hdr.ipv4.src_addr", "ipv4")
    int_sink_table_entries = [
        (
            [
            ("hdr.ipv4.src_addr", "192.168.44.101"), 
            ("hdr.ipv4.dst_addr", "192.168.44.102"),
            ("meta.bridged_meta.src_port", 8001),
            ("meta.bridged_meta.dst_port", 8002)
            ], 
            "Egress.IntSink.remove_int_header", []
        ),
        (
            [
            ("hdr.ipv4.src_addr", "192.168.44.101"), 
            ("hdr.ipv4.dst_addr", "192.168.44.102"),
            ("meta.bridged_meta.src_port", 8002),
            ("meta.bridged_meta.dst_port", 8002)
            ], 
            "Egress.IntSink.remove_int_header", []
        ),
        (
            [
            ("hdr.ipv4.src_addr", "192.168.44.101"), 
            ("hdr.ipv4.dst_addr", "192.168.44.102"),
            ("meta.bridged_meta.src_port", 8003),
            ("meta.bridged_meta.dst_port", 8002)
            ], 
            "Egress.IntSink.remove_int_header", []
        ),
    ]

    logging.info("Programming int_sink_table")
    c.program_table(table_name="Egress.IntSink.int_sink_table", entries=int_sink_table_entries)

    logging.info("Programming mirror session")
    c.add_mirror_entry(session_id=1, egress_port=17)

    int_report_table_entries = [
        ([("meta.bridged_meta.pkt_type", 2)], 
         "Egress.IntReport.do_report_encapsulation", [
             ("src_mac", mac_to_byte_array("00:1A:2B:3C:4D:5E")),
             ("src_ip", ip_to_byte_array("192.168.44.44")),
             ("collector_mac", mac_to_byte_array("e4:1d:2d:09:c7:50")),
             ("collector_ip", ip_to_byte_array("192.168.44.203")),
             ("collector_port", 4567)
        ])
    ]

    logging.info("Programming int_report_table")
    c.program_table(table_name="Egress.IntReport.int_report_table", entries=int_report_table_entries)


    c.tear_down()