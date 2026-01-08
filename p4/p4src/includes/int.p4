#ifndef _INT_
#define _INT_

control IntSourceSink(
    inout my_ingress_headers_t hdr,
    inout my_ingress_metadata_t meta,
    in ingress_intrinsic_metadata_t ig_intr_md,
    in ingress_intrinsic_metadata_from_parser_t ig_prsr_md,
    inout ingress_intrinsic_metadata_for_deparser_t ig_dprsr_md,
    inout ingress_intrinsic_metadata_for_tm_t ig_tm_md) {

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) int_source_counter;
    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) int_sink_counter;

    action set_source() {
        meta.bridged_meta.is_source = 1;
        int_source_counter.count();
    }

    table int_source_table {
        key = {
            ig_intr_md.ingress_port: exact;
        }
        actions = {
            set_source;
            @defaultonly NoAction;
        }
        size = MAX_PORTS;
        const default_action = NoAction;
        counters = int_source_counter;
    }

    action _set_mirror() {
        ig_dprsr_md.mirror_type = MIRROR_TYPE_I2E;
        meta.mirror_session_id = 1;
        meta.pkt_type = PKT_TYPE_MIRROR;
    }

    action set_sink(PortId_t sink_reporting_port) {
        meta.bridged_meta.is_sink = 1;
        meta.bridged_meta.sink_reporting_port = sink_reporting_port;
        _set_mirror();
        int_sink_counter.count();
    }

    table int_sink_table {
        key = {
            ig_intr_md.ingress_port: exact; 
            hdr.ipv4.dst_addr: exact;
        }
        actions = {
            set_sink;
            @defaultonly NoAction;
        }
        size = MAX_PORTS;
        const default_action = NoAction;
        counters = int_sink_counter;
    }

    apply {
        int_source_table.apply();
        int_sink_table.apply();
    }

}

control IntSource(
    inout my_ingress_headers_t hdr,
    inout my_ingress_metadata_t meta,
    in ingress_intrinsic_metadata_t ig_intr_md,
    in ingress_intrinsic_metadata_from_parser_t ig_prsr_md,
    inout ingress_intrinsic_metadata_for_deparser_t ig_dprsr_md,
    inout ingress_intrinsic_metadata_for_tm_t ig_tm_md) {

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) int_source_counter;

    action add_int_header() {

        /************************** Add slicescope shim header **************************/
        hdr.slicescope_shim.setValid();
        hdr.slicescope_shim.dscp = hdr.ipv4.dscp;
        hdr.slicescope_shim._pad1 = 0;
        hdr.slicescope_shim.hop_count = 0;
        hdr.slicescope_shim.total_length_bytes = SLICESCOPE_HEADER_LEN;
        hdr.slicescope_shim.bitmap = 0;

        /************************** Modify existing TCP/UDP **************************/
        hdr.ipv4.total_len = hdr.ipv4.total_len + SLICESCOPE_HEADER_LEN;
        hdr.udp.length_ = hdr.udp.length_ + SLICESCOPE_HEADER_LEN;
        hdr.ipv4.dscp = ip_dscp_t.SLICESCOPE;

        int_source_counter.count();

    }

    table int_source_table {
        key = {
            ig_intr_md.ingress_port: exact;
            hdr.ipv4.src_addr: exact;
            hdr.ipv4.dst_addr: exact;
            meta.bridged_meta.src_port: exact;
            meta.bridged_meta.dst_port: exact;
        }
        actions = {
            add_int_header;
            @defaultonly NoAction;
        }
        size = INT_SOURCE_TABLE_SIZE;
        const default_action = NoAction;
        counters = int_source_counter;
    }

    apply {
        int_source_table.apply();
        
    }

}

control IntTransit(
    inout my_egress_headers_t hdr,
    inout my_egress_metadata_t meta,
    in egress_intrinsic_metadata_t eg_intr_md,
    in egress_intrinsic_metadata_from_parser_t eg_prsr_md,
    inout egress_intrinsic_metadata_for_deparser_t eg_dprsr_md,
    inout egress_intrinsic_metadata_for_output_port_t eg_oport_md) {

    /* Loss computation */
    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) e2h_loss_prev_register;
    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) e2h_loss_emb_register;


    /********************************** Path-wise metadata ***********************************/
    

    /********************************** Path-wise metadata : Update lengths ***********************************/
    /* Since the compiler complains that actions should be single-stage, we have to do the update in one-shot */

    
    // /************************ Choose buckets *******************************************************/
    // action get_row_1() {
    //     meta.chosen_index = meta.r1_index;
    // }

    // action get_row_2() {
    //     meta.chosen_index = meta.r2_index;
    // }

    // table get_hash_table_row_table {
    //     key = {
    //         meta.bit_r1: exact;
    //         meta.bit_r2: exact;
    //     }
    //     actions = {
    //         get_row_1;
    //         get_row_2;
    //     }

    //     size = 16;  /* 2^4 = 16 for d = 4 */
    //     const default_action = get_row_1; /* no match found */

    //     const entries = {
    //         (0, 0): get_row_1();
    //         (0, 1): get_row_2();
    //         (1, 0): get_row_1();
    //         (1, 1): get_row_1();
    //     }
    // }

    

    apply {

    }

}

/* Do pre-computations (e.g., header lengths) which could not be done in the Egress Parser */
control IntEgressPrecompute(
    inout my_egress_headers_t hdr,
    inout my_egress_metadata_t meta,
    in egress_intrinsic_metadata_t eg_intr_md,
    in egress_intrinsic_metadata_from_parser_t eg_prsr_md,
    inout egress_intrinsic_metadata_for_deparser_t eg_dprsr_md,
    inout egress_intrinsic_metadata_for_output_port_t eg_oport_md) {

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) variable_stack_precompute_counter;

    action variable_stack_precompute_1() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 4;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_2() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 4;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_3() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_4() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 4;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_5() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_6() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_7() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_8() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 4;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_9() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_10() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_11() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_12() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_13() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_14() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_15() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 16;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_16() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 4;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_17() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_18() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_19() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_20() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_21() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_22() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_23() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 16;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_24() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 8;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_25() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_26() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_27() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 16;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_28() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 12;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_29() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 16;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_30() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 16;
        variable_stack_precompute_counter.count();
    }

    action variable_stack_precompute_31() {
        meta.int_length_bytes_egress = meta.int_length_bytes_egress + 20;
        variable_stack_precompute_counter.count();
    }



    table variable_stack_precompute_table {
        key = {
            hdr.slicescope_shim.bitmap: exact;
        }
        actions = {
            variable_stack_precompute_1;
            variable_stack_precompute_2;
            variable_stack_precompute_3;
            variable_stack_precompute_4;
            variable_stack_precompute_5;
            variable_stack_precompute_6;
            variable_stack_precompute_7;
            variable_stack_precompute_8;
            variable_stack_precompute_9;
            variable_stack_precompute_10;
            variable_stack_precompute_11;
            variable_stack_precompute_12;
            variable_stack_precompute_13;
            variable_stack_precompute_14;
            variable_stack_precompute_15;
            variable_stack_precompute_16;
            variable_stack_precompute_17;
            variable_stack_precompute_18;
            variable_stack_precompute_19;
            variable_stack_precompute_20;
            variable_stack_precompute_21;
            variable_stack_precompute_22;
            variable_stack_precompute_23;
            variable_stack_precompute_24;
            variable_stack_precompute_25;
            variable_stack_precompute_26;
            variable_stack_precompute_27;
            variable_stack_precompute_28;
            variable_stack_precompute_29;
            variable_stack_precompute_30;
            variable_stack_precompute_31;

            @defaultonly NoAction;
        }
        size = 32;
        const default_action = NoAction;
        const entries = {
            (0x01): variable_stack_precompute_1();
            (0x02): variable_stack_precompute_2();
            (0x03): variable_stack_precompute_3();
            (0x04): variable_stack_precompute_4();
            (0x05): variable_stack_precompute_5();
            (0x06): variable_stack_precompute_6();
            (0x07): variable_stack_precompute_7();
            (0x08): variable_stack_precompute_8();
            (0x09): variable_stack_precompute_9();
            (0x0a): variable_stack_precompute_10();
            (0x0b): variable_stack_precompute_11();
            (0x0c): variable_stack_precompute_12();
            (0x0d): variable_stack_precompute_13();
            (0x0e): variable_stack_precompute_14();
            (0x0f): variable_stack_precompute_15();
            (0x10): variable_stack_precompute_16();
            (0x11): variable_stack_precompute_17();
            (0x12): variable_stack_precompute_18();
            (0x13): variable_stack_precompute_19();
            (0x14): variable_stack_precompute_20();
            (0x15): variable_stack_precompute_21();
            (0x16): variable_stack_precompute_22();
            (0x17): variable_stack_precompute_23();
            (0x18): variable_stack_precompute_24();
            (0x19): variable_stack_precompute_25();
            (0x1a): variable_stack_precompute_26();
            (0x1b): variable_stack_precompute_27();
            (0x1c): variable_stack_precompute_28();
            (0x1d): variable_stack_precompute_29();
            (0x1e): variable_stack_precompute_30();
            (0x1f): variable_stack_precompute_31();

        }
        counters = variable_stack_precompute_counter;
    }

    action compute_udp_payload_length() {
        meta.udp_payload_length_bytes = meta.udp_length_bytes_original - 8; /* UDP header length */
    }

    apply {

        /* At this point bridged_meta.int_length_bytes only contains shim and per-hop metadata 
         * We don't want to update bridged_meta.int_length_bytes with intermediate and path-wise lengths from parsing
         * because then we need to think about subtracting length incase those fields are omitted at this hop. 

         * Here, we use meta.int_length_bytes_egress to store the INT length of the incoming packet at the egress 
         * The length computation is done partially in the parser and partially in the precompute.
         */
        // meta.int_length_bytes_egress = meta.bridged_meta.int_length_bytes;

        variable_stack_precompute_table.apply();

        /* Once we have the INT length of the incoming packet, we can find original header lengths */
        meta.ipv4_length_bytes_original = hdr.ipv4.total_len - meta.int_length_bytes_egress;
        meta.udp_length_bytes_original = hdr.udp.length_ - meta.int_length_bytes_egress;

        compute_udp_payload_length();
    }

}

control IntSink(
    inout my_egress_headers_t hdr,
    inout my_egress_metadata_t meta,
    in egress_intrinsic_metadata_t eg_intr_md,
    in egress_intrinsic_metadata_from_parser_t eg_prsr_md,
    inout egress_intrinsic_metadata_for_deparser_t eg_dprsr_md,
    inout egress_intrinsic_metadata_for_output_port_t eg_oport_md) {

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) int_sink_counter;

    action remove_int_header() {
        /* Restore original headers */
        hdr.ipv4.dscp = hdr.slicescope_shim.dscp;

        /* int length needs to be pre-computed in the parser */
        hdr.ipv4.total_len = hdr.ipv4.total_len - meta.bridged_meta.int_length_bytes;
        hdr.udp.length_ = hdr.udp.length_ - meta.bridged_meta.int_length_bytes;


        /* Remove INT shim + INT metadata header */
        hdr.slicescope_shim.setInvalid();
       
        /* Remove INT metadata. It should already be in the report */
        hdr.slicescope_per_hop.setInvalid();        /* per-hop metadata from this hop */
        hdr.slicescope_per_hop_stack.setInvalid();  /* per-hop metadata from previous hops */
        hdr.slicescope_intermediate_flowsize.setInvalid();
        hdr.slicescope_path_wise_latency.setInvalid();
        hdr.slicescope_path_wise_loss.setInvalid();
        hdr.slicescope_path_wise_jitter.setInvalid();
        hdr.slicescope_path_wise_bandwidth.setInvalid();

        int_sink_counter.count();
    }

    table int_sink_table {
        key = {
            hdr.ipv4.src_addr: exact;
            hdr.ipv4.dst_addr: exact;
            meta.bridged_meta.src_port: exact;
            meta.bridged_meta.dst_port: exact;
        }
        actions = {
            remove_int_header;
            @defaultonly NoAction;
        }
        size = INT_SINK_TABLE_SIZE;
        const default_action = NoAction;
        counters = int_sink_counter;
    }

    apply {

        

        if(hdr.slicescope_shim.isValid() && meta.bridged_meta.is_sink == 1 && meta.bridged_meta.pkt_type == PKT_TYPE_NORMAL){
            int_sink_table.apply();
        }

    }


}

control IntReport(
    inout my_egress_headers_t hdr,
    inout my_egress_metadata_t meta,
    in egress_intrinsic_metadata_t eg_intr_md,
    in egress_intrinsic_metadata_from_parser_t eg_prsr_md,
    inout egress_intrinsic_metadata_for_deparser_t eg_dprsr_md,
    inout egress_intrinsic_metadata_for_output_port_t eg_oport_md) {

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) int_report_counter;

    /* INT Report structure */
    /* [Eth][IP][UDP][INT REPORT HDR] [[ETH][IP][UDP/TCP][INT SHIM][INT HEADER][INT DATA]] */
    action do_report_encapsulation(bit<48> src_mac, bit<32> src_ip, bit<48> collector_mac, bit<32> collector_ip, bit<16> collector_port) {

        // Ethernet **********************************************************
        hdr.report_ethernet.setValid();
        hdr.report_ethernet.dst_addr = collector_mac;
        hdr.report_ethernet.src_addr = src_mac;
        hdr.report_ethernet.ether_type = ether_type_t.IPV4;

        // IPv4 **************************************************************
        hdr.report_ipv4.setValid();
        hdr.report_ipv4.version = 4;
        hdr.report_ipv4.ihl = 5;
        hdr.report_ipv4.dscp = 0;
        hdr.report_ipv4.ecn = 0;

        // [IP = 20][UDP = 8][REPORT = 5][ETH = 14][IP = 20][UDP = 8][INT]
        hdr.report_ipv4.total_len = (bit<16>)(20 + 8 + SLICESCOPE_REPORT_HEADER_LEN + 14 + 20 + 8 + meta.bridged_meta.int_length_bytes);

        hdr.report_ipv4.identification = 0;
        hdr.report_ipv4.flags = 0;
        hdr.report_ipv4.frag_offset = 0;
        hdr.report_ipv4.ttl = 64;
        hdr.report_ipv4.protocol = 17; // UDP
        hdr.report_ipv4.src_addr = src_ip;
        hdr.report_ipv4.dst_addr = collector_ip;

        // UDP ***************************************************************
        hdr.report_udp.setValid();
        hdr.report_udp.src_port = 8001;
        hdr.report_udp.dst_port = collector_port;

        // [UDP = 8][REPORT = 5][ETH = 14][IP = 20][UDP = 8][INT]
        hdr.report_udp.length_ = (bit<16>)(8 + SLICESCOPE_REPORT_HEADER_LEN + 14 + 20 + 8 + meta.bridged_meta.int_length_bytes);

        // Slicescope Report header ****************************************************
        hdr.slicescope_report.setValid();
        hdr.slicescope_report.length_bytes = SLICESCOPE_REPORT_HEADER_LEN;
        hdr.slicescope_report.seq_no = 0;
        hdr.slicescope_report.timestamp = eg_prsr_md.global_tstamp;

        int_report_counter.count();
    }

    table int_report_table {
        key = {
            meta.bridged_meta.pkt_type: exact;
        }
        actions = {
            do_report_encapsulation;
            @defaultonly NoAction;
        }
        size = INT_SINK_TABLE_SIZE;
        const default_action = NoAction;
        counters = int_report_counter;
    }

    apply {

        if(hdr.slicescope_shim.isValid() && meta.bridged_meta.is_sink == 1 && meta.bridged_meta.pkt_type == PKT_TYPE_MIRROR){
            /* wrap in report and send */
            int_report_table.apply();
        }

    }


}

#endif /* _INT_ */