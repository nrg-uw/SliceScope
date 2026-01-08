#ifndef _PARSER_
#define _PARSER_

parser IntIngressParser(
    packet_in pkt,
    out my_ingress_headers_t hdr,
    out my_ingress_metadata_t meta,
    out ingress_intrinsic_metadata_t ig_intr_md) {

    state start {
        transition parse_ethernet;
        
    }

    state parse_ethernet {
        pkt.extract(hdr.ethernet);
        transition select(hdr.ethernet.ether_type) {
            ether_type_t.IPV4:  parse_ipv4;
            default: accept;
        }
    }

    state parse_ipv4 {
        pkt.extract(hdr.ipv4);
        transition select(hdr.ipv4.protocol) {
            ip_protocol_t.TCP: parse_tcp;
            ip_protocol_t.UDP: parse_udp;
            default: accept;
        }
    }

    state parse_tcp {
        pkt.extract(hdr.tcp);
        meta.bridged_meta.setValid();
        meta.bridged_meta.src_port = hdr.tcp.src_port;
        meta.bridged_meta.dst_port = hdr.tcp.dst_port;
        transition accept;
    }

    state parse_udp {
        pkt.extract(hdr.udp);
        meta.bridged_meta.setValid();
        meta.bridged_meta.src_port = hdr.udp.src_port;
        meta.bridged_meta.dst_port = hdr.udp.dst_port;
        transition accept;
    }
}

parser IntEgressParser(
    packet_in pkt,
    out my_egress_headers_t hdr,
    out my_egress_metadata_t meta,
    out egress_intrinsic_metadata_t eg_intr_md) {

    state start {

        /* Initialize the metadata */
        meta.hop_latency = 0;
        meta.hop_latency_emb = 0;
        meta.flow_size_prev = 0;
        meta.flow_size_emb = 0;
        meta.flow_size_sent = 0;
        meta.loss = 0;
        meta.jitter = 0;
        meta.delta_flow_size = 0;
        meta.delta_time = 0;
        meta.bandwidth = 0;
        meta.int_length_bytes_egress = 0;
        meta.ipv4_length_bytes_original = 0;
        meta.udp_length_bytes_original = 0;
        meta.udp_payload_length_bytes = 0;

        meta.bit_flowsize = 0;
        meta.bit_latency = 0;
        meta.bit_loss = 0;
        meta.bit_jitter = 0;
        meta.bit_bandwidth = 0;

        meta.prev_switch_id = 0;
        meta.latency_prev_hop = 0;
        meta.latency_curr = 0;
        meta.latency_delta = 0;
        meta.latency_theshold = 0;

        transition parse_metadata;
    }

    state parse_metadata {
        mirror_bridged_metadata_t mirror_md = pkt.lookahead<mirror_bridged_metadata_t>();
        transition select(mirror_md.pkt_type) {
            PKT_TYPE_NORMAL: parse_bridge;
            PKT_TYPE_MIRROR: parse_mirror;
            PKT_TYPE_DEFAULT: parse_bridge; /* This should not be hit; but just in-case */
            default: accept;
        }
    }

    state parse_mirror {
        pkt.extract(meta.bridged_meta);
        transition parse_ethernet;
    }

    state parse_bridge {
        /* Extract the bridge metadata */
        pkt.extract(meta.bridged_meta);
        transition parse_ethernet;
    }

    state parse_ethernet {
        pkt.extract(hdr.ethernet);
        transition select(hdr.ethernet.ether_type) {
            ether_type_t.IPV4:  parse_ipv4;
            default: accept;
        }
    }

    state parse_ipv4 {
        pkt.extract(hdr.ipv4);
        transition select(hdr.ipv4.protocol) {
            ip_protocol_t.TCP: parse_tcp;
            ip_protocol_t.UDP: parse_udp;
            default: accept;
        }
    }

    state parse_tcp {
        pkt.extract(hdr.tcp);
        meta.bridged_meta.setValid();
        meta.bridged_meta.src_port = hdr.tcp.src_port;
        meta.bridged_meta.dst_port = hdr.tcp.dst_port;
        transition select(hdr.ipv4.dscp){
            ip_dscp_t.SLICESCOPE: parse_slicescope_shim;
            default: accept;
        }
    }

    state parse_udp {
        pkt.extract(hdr.udp);
        meta.bridged_meta.setValid();
        meta.bridged_meta.src_port = hdr.udp.src_port;
        meta.bridged_meta.dst_port = hdr.udp.dst_port;
        transition select(hdr.ipv4.dscp){
            ip_dscp_t.SLICESCOPE: parse_slicescope_shim;
            default: accept;
        }
    }

    state parse_slicescope_shim {
        pkt.extract(hdr.slicescope_shim);
        hdr.slicescope_shim.total_length_bytes = SLICESCOPE_HEADER_LEN;
        transition parse_slicescope_per_hop_stack;
    }

    state parse_slicescope_per_hop_stack {
        transition select(hdr.slicescope_shim.hop_count) {
            (0x0): parse_slicescope_per_hop_stack_0; 
            (0x1): parse_slicescope_per_hop_stack_1;
            (0x2): parse_slicescope_per_hop_stack_2;
            (0x3): parse_slicescope_per_hop_stack_3;
            (0x4): parse_slicescope_per_hop_stack_4;
            (0x5): parse_slicescope_per_hop_stack_5;
            (0x6): parse_slicescope_per_hop_stack_6;
            default: accept;
        }
    }

    state parse_slicescope_per_hop_stack_0 {
        meta.bridged_meta.int_length_bytes = SLICESCOPE_HEADER_LEN;
        meta.int_length_bytes_egress = SLICESCOPE_HEADER_LEN;
        transition parse_slicescope_stack;
    }

    state parse_slicescope_per_hop_stack_1 {
        pkt.extract(hdr.slicescope_per_hop_stack, 24);
        /* Seems like we can't set header values in the parser 
         * So store the value in the metdata
         */
        // hdr.slicescope_shim.total_length_bytes = SLICESCOPE_HEADER_LEN + 3;
        meta.bridged_meta.int_length_bytes = SLICESCOPE_HEADER_LEN + 3;
        meta.int_length_bytes_egress = SLICESCOPE_HEADER_LEN + 3;
        transition parse_slicescope_stack;
    }

    state parse_slicescope_per_hop_stack_2 {
        slicescope_hop_stack_holder_1 holder = pkt.lookahead<slicescope_hop_stack_holder_1>();
        meta.prev_switch_id = (bit<8>) holder.node_id;
        pkt.extract(hdr.slicescope_per_hop_stack, 48);
        meta.bridged_meta.int_length_bytes = SLICESCOPE_HEADER_LEN + 6;
        meta.int_length_bytes_egress = SLICESCOPE_HEADER_LEN + 6;
        transition parse_slicescope_stack;
    }

    state parse_slicescope_per_hop_stack_3 {
        slicescope_hop_stack_holder_2 holder = pkt.lookahead<slicescope_hop_stack_holder_2>();
        meta.prev_switch_id = (bit<8>) holder.node_id;
        pkt.extract(hdr.slicescope_per_hop_stack, 72);
        meta.bridged_meta.int_length_bytes = SLICESCOPE_HEADER_LEN + 9;
        meta.int_length_bytes_egress = SLICESCOPE_HEADER_LEN + 9;
        transition parse_slicescope_stack;
    }

    state parse_slicescope_per_hop_stack_4 {
        slicescope_hop_stack_holder_3 holder = pkt.lookahead<slicescope_hop_stack_holder_3>();
        meta.prev_switch_id = (bit<8>) holder.node_id;
        pkt.extract(hdr.slicescope_per_hop_stack, 96);
        meta.bridged_meta.int_length_bytes = SLICESCOPE_HEADER_LEN + 12;
        meta.int_length_bytes_egress = SLICESCOPE_HEADER_LEN + 12;
        transition parse_slicescope_stack;
    }

    state parse_slicescope_per_hop_stack_5 {
        slicescope_hop_stack_holder_4 holder = pkt.lookahead<slicescope_hop_stack_holder_4>();
        meta.prev_switch_id = (bit<8>) holder.node_id;
        pkt.extract(hdr.slicescope_per_hop_stack, 120);
        meta.bridged_meta.int_length_bytes = SLICESCOPE_HEADER_LEN + 15;
        meta.int_length_bytes_egress = SLICESCOPE_HEADER_LEN + 15;
        transition parse_slicescope_stack;
    }

    state parse_slicescope_per_hop_stack_6 {
        slicescope_hop_stack_holder_5 holder = pkt.lookahead<slicescope_hop_stack_holder_5>();
        meta.prev_switch_id = (bit<8>) holder.node_id;
        pkt.extract(hdr.slicescope_per_hop_stack, 144);
        meta.bridged_meta.int_length_bytes = SLICESCOPE_HEADER_LEN + 18;
        meta.int_length_bytes_egress = SLICESCOPE_HEADER_LEN + 18;
        transition parse_slicescope_stack;
    }

    state parse_slicescope_stack {
        /* Bitmap Description:
        *
        * The 8-bit bitmap combines intermediate and path-wise metadata:
        * - Bits 7-4: Intermediate Metadata
        * - Bits 3-0: Path-wise Metadata
        *
        * Each bit in the intermediate metadata bitmap represents the presence of a specific metadata:
        * - Bit 7: Reserved (0)
        * - Bit 6: Reserved (0)
        * - Bit 5: Reserved (0)
        * - Bit 4: Flowsize
        *
        * Each bit in the path-wise metadata bitmap represents the presence of a specific metadata:
        * - Bit 3: Latency
        * - Bit 2: Loss
        * - Bit 1: Jitter
        * - Bit 0: Bandwidth
        *
        * The table below shows the meaning of each possible value of the combined bitmap:
        *
        * Bit 4 | Bit 3 | Bit 2 | Bit 1 | Bit 0 | Hex  | Dec | Intermediate| Path-wise Metadata
        * -------------------------------------------------------------------------------------------------
        *   0   |   0   |   0   |   0   |   0   | 0x00 |  0  | None        | None
        *   0   |   0   |   0   |   0   |   1   | 0x01 |  1  | None        | Bandwidth
        *   0   |   0   |   0   |   1   |   0   | 0x02 |  2  | None        | Jitter
        *   0   |   0   |   0   |   1   |   1   | 0x03 |  3  | None        | Jitter and Bandwidth
        *   0   |   0   |   1   |   0   |   0   | 0x04 |  4  | None        | Loss
        *   0   |   0   |   1   |   0   |   1   | 0x05 |  5  | None        | Loss and Bandwidth
        *   0   |   0   |   1   |   1   |   0   | 0x06 |  6  | None        | Loss and Jitter
        *   0   |   0   |   1   |   1   |   1   | 0x07 |  7  | None        | Loss, Jitter and Bandwidth
        *   0   |   1   |   0   |   0   |   0   | 0x08 |  8  | None        | Latency
        *   0   |   1   |   0   |   0   |   1   | 0x09 |  9  | None        | Latency and Bandwidth
        *   0   |   1   |   0   |   1   |   0   | 0x0A | 10  | None        | Latency and Jitter
        *   0   |   1   |   0   |   1   |   1   | 0x0B | 11  | None        | Latency, Jitter and Bandwidth
        *   0   |   1   |   1   |   0   |   0   | 0x0C | 12  | None        | Latency and Loss
        *   0   |   1   |   1   |   0   |   1   | 0x0D | 13  | None        | Latency, Loss and Bandwidth
        *   0   |   1   |   1   |   1   |   0   | 0x0E | 14  | None        | Latency, Loss and Jitter
        *   0   |   1   |   1   |   1   |   1   | 0x0F | 15  | None        | Latency, Loss, Jitter and Bandwidth
        *   1   |   0   |   0   |   0   |   0   | 0x10 | 16  | Flowsize    | None
        *   1   |   0   |   0   |   0   |   1   | 0x11 | 17  | Flowsize    | Bandwidth
        *   1   |   0   |   0   |   1   |   0   | 0x12 | 18  | Flowsize    | Jitter
        *   1   |   0   |   0   |   1   |   1   | 0x13 | 19  | Flowsize    | Jitter and Bandwidth
        *   1   |   0   |   1   |   0   |   0   | 0x14 | 20  | Flowsize    | Loss
        *   1   |   0   |   1   |   0   |   1   | 0x15 | 21  | Flowsize    | Loss and Bandwidth
        *   1   |   0   |   1   |   1   |   0   | 0x16 | 22  | Flowsize    | Loss and Jitter
        *   1   |   0   |   1   |   1   |   1   | 0x17 | 23  | Flowsize    | Loss, Jitter and Bandwidth
        *   1   |   1   |   0   |   0   |   0   | 0x18 | 24  | Flowsize    | Latency
        *   1   |   1   |   0   |   0   |   1   | 0x19 | 25  | Flowsize    | Latency and Bandwidth
        *   1   |   1   |   0   |   1   |   0   | 0x1A | 26  | Flowsize    | Latency and Jitter
        *   1   |   1   |   0   |   1   |   1   | 0x1B | 27  | Flowsize    | Latency, Jitter and Bandwidth
        *   1   |   1   |   1   |   0   |   0   | 0x1C | 28  | Flowsize    | Latency and Loss
        *   1   |   1   |   1   |   0   |   1   | 0x1D | 29  | Flowsize    | Latency, Loss and Bandwidth
        *   1   |   1   |   1   |   1   |   0   | 0x1E | 30  | Flowsize    | Latency, Loss and Jitter
        *   1   |   1   |   1   |   1   |   1   | 0x1F | 31  | Flowsize    | Latency, Loss, Jitter and Bandwidth
        */
        transition select(hdr.slicescope_shim.bitmap){
            (0x00): accept; /* Empty stack */
            (0x01): parse_slicescope_stack_1;
            (0x02): parse_slicescope_stack_2;
            (0x03): parse_slicescope_stack_3;
            (0x04): parse_slicescope_stack_4;
            (0x05): parse_slicescope_stack_5;
            (0x06): parse_slicescope_stack_6;
            (0x07): parse_slicescope_stack_7;
            (0x08): parse_slicescope_stack_8;
            (0x09): parse_slicescope_stack_9;
            (0x0A): parse_slicescope_stack_10;
            (0x0B): parse_slicescope_stack_11;
            (0x0C): parse_slicescope_stack_12;
            (0x0D): parse_slicescope_stack_13;
            (0x0E): parse_slicescope_stack_14;
            (0x0F): parse_slicescope_stack_15;
            (0x10): parse_slicescope_stack_16;
            (0x11): parse_slicescope_stack_17;
            (0x12): parse_slicescope_stack_18;
            (0x13): parse_slicescope_stack_19;
            (0x14): parse_slicescope_stack_20;
            (0x15): parse_slicescope_stack_21;
            (0x16): parse_slicescope_stack_22;
            (0x17): parse_slicescope_stack_23;
            (0x18): parse_slicescope_stack_24;
            (0x19): parse_slicescope_stack_25;
            (0x1A): parse_slicescope_stack_26;
            (0x1B): parse_slicescope_stack_27;
            (0x1C): parse_slicescope_stack_28;
            (0x1D): parse_slicescope_stack_29;
            (0x1E): parse_slicescope_stack_30;
            (0x1F): parse_slicescope_stack_31;
            default: accept;
        }
    }

    /* 0x01 */
    state parse_slicescope_stack_1 {
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x02 */
    state parse_slicescope_stack_2 {
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x03 */
    state parse_slicescope_stack_3 {
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x04 */
    state parse_slicescope_stack_4 {
        pkt.extract(hdr.slicescope_path_wise_loss);
        transition accept;
    }

    /* 0x05 */
    state parse_slicescope_stack_5 {
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x06 */
    state parse_slicescope_stack_6 {
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x07 */
    state parse_slicescope_stack_7 {
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x08 */
    state parse_slicescope_stack_8 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        transition accept;
    }

    /* 0x09 */
    state parse_slicescope_stack_9 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x0A */
    state parse_slicescope_stack_10 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x0B */
    state parse_slicescope_stack_11 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x0C */
    state parse_slicescope_stack_12 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        transition accept;
    }

    /* 0x0D */
    state parse_slicescope_stack_13 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x0E */
    state parse_slicescope_stack_14 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x0F */
    state parse_slicescope_stack_15 {
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x10 */
    state parse_slicescope_stack_16 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        transition accept;
    }

    /* 0x11 */
    state parse_slicescope_stack_17 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x12 */
    state parse_slicescope_stack_18 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x13 */
    state parse_slicescope_stack_19 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x14 */
    state parse_slicescope_stack_20 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_loss);
        transition accept;
    }

    /* 0x15 */
    state parse_slicescope_stack_21 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x16 */
    state parse_slicescope_stack_22 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x17 */
    state parse_slicescope_stack_23 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x18 */
    state parse_slicescope_stack_24 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        transition accept;
    }

    /* 0x19 */
    state parse_slicescope_stack_25 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x1A */
    state parse_slicescope_stack_26 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x1B */
    state parse_slicescope_stack_27 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x1C */
    state parse_slicescope_stack_28 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        transition accept;
    }

    /* 0x1D */
    state parse_slicescope_stack_29 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    /* 0x1E */
    state parse_slicescope_stack_30 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        transition accept;
    }

    /* 0x1F */
    state parse_slicescope_stack_31 {
        pkt.extract(hdr.slicescope_intermediate_flowsize);
        pkt.extract(hdr.slicescope_path_wise_latency);
        pkt.extract(hdr.slicescope_path_wise_loss);
        pkt.extract(hdr.slicescope_path_wise_jitter);
        pkt.extract(hdr.slicescope_path_wise_bandwidth);
        transition accept;
    }

    

}

#endif /* _PARSER_ */