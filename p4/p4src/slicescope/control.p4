#ifndef _SLICESCOPE_
#define _SLICESCOPE_

control SlicescopeControl(
    inout my_egress_headers_t hdr,
    inout my_egress_metadata_t meta,
    in egress_intrinsic_metadata_t eg_intr_md,
    in egress_intrinsic_metadata_from_parser_t eg_prsr_md,
    inout egress_intrinsic_metadata_for_deparser_t eg_dprsr_md,
    inout egress_intrinsic_metadata_for_output_port_t eg_oport_md) {

    /*******************************************************************************************
    ************************** PER-HOP METADATA ***********************************************
    ********************************************************************************************/

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) int_transit_per_hop_counter;

    action add_int_per_hop_metadata() {

        /* Set per-hop metadata */
        hdr.slicescope_per_hop.setValid();
        hdr.slicescope_per_hop.node_id = (bit<16>) meta.bridged_meta.switch_id;
        hdr.slicescope_shim.hop_count = hdr.slicescope_shim.hop_count + 1;

        /* Update bridged metadata */
        meta.bridged_meta.new_bytes = SLICESCOPE_PER_HOP_LEN;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + SLICESCOPE_PER_HOP_LEN;

        int_transit_per_hop_counter.count();
    }

    table int_transit_per_hop_table {
        key = {
            meta.bridged_meta.switch_id: exact;
            meta.bridged_meta.pkt_type: exact;
            hdr.ipv4.dscp: exact;
        }
        actions = {
            add_int_per_hop_metadata;
            @defaultonly NoAction;
        }
        size = INT_TRANSIT_TABLE_SIZE;
        const default_action = NoAction;
        counters = int_transit_per_hop_counter;
    }

    /*******************************************************************************************
    ************************** HASH TABLE LOOKUP ***********************************************
    ********************************************************************************************/
    

    Hash<bit<16>>(HashAlgorithm_t.CRC8) hash_0;  /* hash for key */
    Hash<register_index_t>(HashAlgorithm_t.CRC8) hash_1;

    /* key register for r1
     * stores key for each bucket in r1
     */
    Register<bit<16>, register_index_t>(REGISTER_SIZE, 16w0) key_register;
    /* register action outputs 1 if lookup success i.e., key found at index */
    RegisterAction<bit<16>,register_index_t,bit<1>> (key_register) key_register_action = {
        void apply(inout bit<16> value, out bit<1> read_value) {
            bit<16> last_value = value; /* existing key in bucket */
            value = meta.key; /* write new key (current packet) */
            read_value = (bit<1>)(value == last_value);  /* hash table row hit */
        }
    };

    /* lookup bucket index in row 1*/
    action lookup_r1(register_index_t reg_index) {
        meta.bit_r1 = key_register_action.execute(reg_index);
        meta.r1_index = reg_index;
    }

    /************************** PATH METRICS (E2E LATENCY) *************************************************/

    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) e2e_lat_prev_register;
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (e2e_lat_prev_register) e2e_lat_prev_lookup = {
        void apply(inout register_entry_t value, out register_entry_t read_value) {
            read_value = value;
        }
    };
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (e2e_lat_prev_register) e2e_lat_prev_update = {
        void apply(inout register_entry_t value, out register_entry_t read_value) {
            value = hdr.slicescope_path_wise_latency.e2h_latency; /* update using value from packet */
            read_value = value;
        }
    };

    Register<latency_pair_t, register_index_t>(REGISTER_SIZE) e2e_lat_emb_register;
    RegisterAction<latency_pair_t,register_index_t,bit<1>> (e2e_lat_emb_register) e2e_lat_emb_delta = {
        void apply(inout latency_pair_t value, out bit<1> read_value) {
            read_value = 0;
            int<32> last_value = value.first; /* previous value from register */
            bool condition_lo = (meta.latency_curr - last_value) <= LATENCY_DELTA;
            bool condition_hi = (last_value - meta.latency_curr) <= LATENCY_DELTA;

            bool within_threshold = condition_lo && condition_hi;
            bool outside_threshold = !condition_lo || !condition_hi;

            value.second = meta.latency_curr - last_value; /* delta; always update; for debug */

            if (within_threshold == true){
                read_value = 0;
                /* value (i.e., register value ) remains unchanged */
            } else if (outside_threshold == true) {
                read_value = 1;
                value.first = meta.latency_curr;
            } 
        }
    };

    
    action lookup_latency_prev_hop_from_packet(register_index_t reg_index) {
        meta.latency_prev_hop = (int<32>) hdr.slicescope_path_wise_latency.e2h_latency;
        e2e_lat_prev_update.execute(reg_index);
    }

    action lookup_latency_prev_hop_from_hash_table(register_index_t reg_index) {
        meta.latency_prev_hop = (int<32>) e2e_lat_prev_lookup.execute(reg_index);
    }

    /************************** AUXILIARY METRICS (HOP LATENCY) *************************************************/
    /* One register action per packet => lookup and update at the same time */
    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) hop_latency_register;
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (hop_latency_register) hop_latency_register_action = {
        void apply(inout register_entry_t value, out register_entry_t read_value) {
            read_value = value;
            value = meta.hop_latency; /* write new value */
        }
    };

    /* Since Tofino allows only one RegisterAction per packet; we lookup and update in one-shot */
    action lookup_and_update_hop_latency(register_index_t reg_index) {
        register_entry_t hop_latency_emb = hop_latency_register_action.execute(reg_index);
        meta.hop_latency_emb = hop_latency_emb;
    }

    /*************************** AUXILIARY METRICS (FLOW SIZE) ***************************************************/
    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) flow_size_prev_register;
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (flow_size_prev_register) flow_size_prev_register_action = {
        void apply(inout register_entry_t value, out register_entry_t read_value) {
            value =  value + (bit<32>) meta.udp_payload_length_bytes;
            read_value = value;
        }
    };

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) compute_flow_size_prev_counter;

    action compute_flow_size_prev_from_register() {
            register_index_t reg_index = (register_index_t) meta.r1_index;
            meta.flow_size_prev = flow_size_prev_register_action.execute(reg_index);
            compute_flow_size_prev_counter.count();
    }

    action compute_flow_size_prev_from_packet() {
        meta.flow_size_prev = hdr.slicescope_intermediate_flowsize.flow_size;
        compute_flow_size_prev_counter.count();
    }

    table compute_flow_size_prev_table {
        key = {
            hdr.slicescope_intermediate_flowsize.isValid(): exact;
        }
        actions = {
            compute_flow_size_prev_from_packet;
            compute_flow_size_prev_from_register;
            @defaultonly NoAction;
        }
        size = 2;
        const default_action = NoAction;
        const entries = {
            (true): compute_flow_size_prev_from_packet();
            (false): compute_flow_size_prev_from_register();
        }
        counters = compute_flow_size_prev_counter;

    }

    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) flow_size_emb_register;
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (flow_size_emb_register) flow_size_emb_register_action = {
        void apply(inout register_entry_t value, out register_entry_t read_value) {
            value =  value + (bit<32>) meta.udp_payload_length_bytes;
            read_value = value;
            
        }
    };

    DirectCounter <bit<32>>(CounterType_t.PACKETS_AND_BYTES) compute_flow_size_emb_counter;

    action compute_flow_size_emb() {
        register_index_t reg_index = (register_index_t) meta.r1_index;
        register_entry_t flow_size_curr = flow_size_emb_register_action.execute(reg_index);
        meta.flow_size_emb = flow_size_curr;
        compute_flow_size_emb_counter.count();
    }

    table compute_flow_size_emb_table {
        key = {
            hdr.ipv4.dscp: exact;
        }
        actions = {
            compute_flow_size_emb;
            @defaultonly NoAction;
        }
        size = 1;
        const default_action = NoAction;
        const entries = {
            (0x18): compute_flow_size_emb();
        }
        counters = compute_flow_size_emb_counter;

    }

    /***************************** REGISTERS FOR DEBUGGING **************************************************/

    /* debug - this register is used to store per-hop loss for debugging */
    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) loss_register;
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (loss_register) loss_register_action = {
        void apply(inout register_entry_t value, out register_entry_t read_value) {
            value =  meta.loss;
            read_value = value;
            
        }
    };

    action store_loss() {
        register_index_t reg_index = (register_index_t) meta.bridged_meta.switch_id;
        loss_register_action.execute(reg_index);
    }

    table store_loss_table {
        key = {
            hdr.ipv4.dscp: exact;
        }
        actions = {
            store_loss;
            @defaultonly NoAction;
        }
        size = 1;
        const default_action = NoAction;
        const entries = {
            (0x18): store_loss();
        }
    }

    /***************************** OTHER METRICS **************************************************************/

    /* Here, we track the bandwidth since it is important for network slices 
     * The main idea is that we are already carrying the flow_size (as auxiliary metric) for computing loss
     * Thus, we only compute delta time for bandwidth calculation */
    Register<register_entry_t, register_index_t>(REGISTER_SIZE, REGISTER_VALUE) time_last_register;
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (time_last_register) time_last_register_action = {
        void apply(inout register_entry_t value, out bit<32> read_value) {
            bit<32> current_tstamp = (bit<32>) eg_prsr_md.global_tstamp;
            bit<32> delta_time =  current_tstamp - value;
            value = current_tstamp;
            read_value = delta_time;
        }
    };

    action compute_bandwidth() {
        register_index_t reg_index = (register_index_t) meta.bridged_meta.switch_id;
        bit<32> delta_time = time_last_register_action.execute(reg_index);
        meta.bandwidth = delta_time;
    }

    table compute_bandwidth_table {
        key = {
            hdr.ipv4.dscp: exact;
            hdr.slicescope_intermediate_flowsize.isValid(): exact;
        }
        actions = {
            compute_bandwidth;
            @defaultonly NoAction;
        }
        size = 1;
        const default_action = NoAction;
        const entries = {
            (0x18, true): compute_bandwidth();
        }
    }

    /****************************************************************************************************
    ******************************* METRIC COMPUTATION **************************************************
    *****************************************************************************************************/

    /***************************** HOP METRICS COMPUTATION **********************************************/
    action compute_hop_latency() {
        meta.hop_latency = (bit<32>)(eg_prsr_md.global_tstamp - meta.bridged_meta.ingress_tstamp);
    }

    action compute_jitter() {
        meta.jitter = (int<32>) meta.hop_latency - (int<32>) meta.hop_latency_emb; 
    }

    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) compute_loss_counter;

    action compute_loss() {
        meta.loss = meta.flow_size_prev - meta.flow_size_emb;
        compute_loss_counter.count();
    }

    /* Using table instead of calling action directly since it makes it easier to attach counters for debugging */
    table compute_loss_table {
        key = {
            hdr.ipv4.dscp: exact;
        }
        actions = {
            compute_loss;
            @defaultonly NoAction;
        }
        size = 1;
        const default_action = NoAction;
        const entries = {
            (0x18): compute_loss();
        }
        counters = compute_loss_counter;

    }

    /***************************** E2E METRICS COMPUTATION **********************************************/

    action compute_latency_current() {
        meta.latency_curr = meta.latency_prev_hop + (int<32>) meta.hop_latency;
    }

    /**************************** DELTA COMPUTATION *****************************************************/

    action compute_latency_delta(register_index_t reg_index) {
        meta.latency_delta = e2e_lat_emb_delta.execute(reg_index);
    }

    

    

    

    /****************************************************************************************************
    ******************************* TELEMETRY DATA INSERTION ********************************************
    *****************************************************************************************************/
    action insert_telemetry_latency() {
        meta.bit_latency = 1;
        hdr.slicescope_path_wise_latency.setValid();
        hdr.slicescope_path_wise_latency.e2h_latency = (bit<32>) meta.latency_curr;
    }

    action remove_telemetry_latency() {
        meta.bit_latency = 0;
        hdr.slicescope_path_wise_latency.setInvalid();
    }

    /* Prepare header lengths for deparsing 
     * Computes and prepares the lengths for use in INTSink 
     */
    action update_header_lengths() {
        hdr.slicescope_shim.total_length_bytes = meta.bridged_meta.int_length_bytes;
        hdr.ipv4.total_len = meta.ipv4_length_bytes_original + meta.bridged_meta.int_length_bytes;
        hdr.udp.length_ = meta.udp_length_bytes_original + meta.bridged_meta.int_length_bytes;;
    }


    /****************************************************************************************************
    ******************************* STATE UPDATE ********************************************************
    *****************************************************************************************************/
    DirectCounter<bit<32>>(CounterType_t.PACKETS_AND_BYTES) int_transit_path_wise_counter;


    action add_intermediate_flowsize(){
        meta.bit_flowsize = 1;
        hdr.slicescope_intermediate_flowsize.setValid();
        hdr.slicescope_intermediate_flowsize.flow_size = meta.flow_size_emb;
    }


    action add_path_wise_latency() {
        meta.bit_latency = 1;
        hdr.slicescope_path_wise_latency.setValid();
        bit<32> e2h_latency = hdr.slicescope_path_wise_latency.e2h_latency;
        hdr.slicescope_path_wise_latency.e2h_latency = e2h_latency + meta.hop_latency;
    }

    action add_path_wise_jitter() {
        meta.bit_jitter = 1;
        hdr.slicescope_path_wise_jitter.setValid();
        int<32> e2h_jitter = hdr.slicescope_path_wise_jitter.e2h_jitter;
        hdr.slicescope_path_wise_jitter.e2h_jitter = e2h_jitter + meta.jitter;

    }

    action add_path_wise_loss() {
        meta.bit_loss = 1;
        hdr.slicescope_path_wise_loss.setValid();
        bit<32> e2h_loss = hdr.slicescope_path_wise_loss.e2h_loss;
        hdr.slicescope_path_wise_loss.e2h_loss = hdr.slicescope_path_wise_loss.e2h_loss + meta.loss;
    }

    /* not used */
    action add_path_wise_bandwidth() {
        meta.bit_bandwidth = 1;
        hdr.slicescope_path_wise_bandwidth.setValid();
        hdr.slicescope_path_wise_bandwidth.e2h_bandwidth = meta.bandwidth; /* fixme: actually delta_time */
    }

    action add_int_path_wise_metadata() {
        add_intermediate_flowsize();
        // add_path_wise_latency();
        add_path_wise_loss();
        add_path_wise_jitter();
        int_transit_path_wise_counter.count();
    }

    table int_transit_path_wise_table {
        key = {
            meta.bridged_meta.switch_id: exact;
            meta.bridged_meta.pkt_type: exact;
            hdr.ipv4.dscp: exact;
        }
        actions = {
            add_int_path_wise_metadata;
            @defaultonly NoAction;
        }
        size = INT_TRANSIT_TABLE_SIZE;
        const default_action = NoAction;
        counters = int_transit_path_wise_counter;
    }



    /****************************************************************************************************
    ******************** TOFINO SPECIFIC OPERATIONS *****************************************************
    *****************************************************************************************************/
    action update_path_wise_length_1 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 4;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 4;
    }

    action update_path_wise_length_2 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_3 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_4 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 4;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 4;
    }

    action update_path_wise_length_5 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_6 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_7 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_8 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 4;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 4;
    }

    action update_path_wise_length_9 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_10 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_11 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_12 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_13 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_14 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_15 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 16;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 16;
    }

    action update_path_wise_length_16 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 4;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 4;
    }

    action update_path_wise_length_17 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_18 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_19 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_20 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_21 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_22 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_23 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 16;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 16;
    }


    action update_path_wise_length_24 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 8;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 8;
    }

    action update_path_wise_length_25 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_26 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_27 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 16;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 16;
    }

    action update_path_wise_length_28 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 12;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 12;
    }

    action update_path_wise_length_29 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 16;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 16;
    }

    action update_path_wise_length_30 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 16;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 16;
    }

    action update_path_wise_length_31 () {
        meta.bridged_meta.new_bytes = meta.bridged_meta.new_bytes + 20;
        meta.bridged_meta.int_length_bytes = meta.bridged_meta.int_length_bytes + 20;
    }

    action set_bitmap_0() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x00;
    }

    action set_bitmap_1() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x01;
        update_path_wise_length_1();
    }

    action set_bitmap_2() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x02;
        update_path_wise_length_2();
    }

    action set_bitmap_3() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x03;
        update_path_wise_length_3();
    }

    action set_bitmap_4() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x04;
        update_path_wise_length_4();
    }

    action set_bitmap_5() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x05;
        update_path_wise_length_5();
    }

    action set_bitmap_6() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x06;
        update_path_wise_length_6();
    }

    action set_bitmap_7() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x07;
        update_path_wise_length_7();
    }

    action set_bitmap_8() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x08;
        update_path_wise_length_8();
    }

    action set_bitmap_9() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x09;
        update_path_wise_length_9();
    }

    action set_bitmap_10() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x0A;
        update_path_wise_length_10();
    }

    action set_bitmap_11() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x0B;
        update_path_wise_length_11();
    }

    action set_bitmap_12() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x0C;
        update_path_wise_length_12();
    }

    action set_bitmap_13() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x0D;
        update_path_wise_length_13();
    }

    action set_bitmap_14() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x0E;
        update_path_wise_length_14();
    }

    action set_bitmap_15() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x0F;
        update_path_wise_length_15();

    }

    action set_bitmap_16() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x10;
        update_path_wise_length_16();
    }

    action set_bitmap_17() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x11;
        update_path_wise_length_17();
    }

    action set_bitmap_18() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x12;
        update_path_wise_length_18();
    }

    action set_bitmap_19() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x13;
        update_path_wise_length_19();
    }

    action set_bitmap_20() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x14;
        update_path_wise_length_20();
    }

    action set_bitmap_21() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x15;
        update_path_wise_length_21();
    }

    action set_bitmap_22() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x16;
        update_path_wise_length_22();
    }

    action set_bitmap_23() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x17;
        update_path_wise_length_23();
    }

    action set_bitmap_24() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x18;
        update_path_wise_length_24();
    }

    action set_bitmap_25() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x19;
        update_path_wise_length_25();
    }

    action set_bitmap_26() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x1A;
        update_path_wise_length_26();
    }

    action set_bitmap_27() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x1B;
        update_path_wise_length_27();
    }

    action set_bitmap_28() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x1C;
        update_path_wise_length_28();
    }

    action set_bitmap_29() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x1D;
        update_path_wise_length_29();
    }

    action set_bitmap_30() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x1E;
        update_path_wise_length_30();
    }

    action set_bitmap_31() {
        hdr.slicescope_shim.bitmap = hdr.slicescope_shim.bitmap | 0x1F;
        update_path_wise_length_31();
    }

    /* The lengths and bitmaps depend on which telemetry items have been inserted after the selective INT logic.
     * This makes it challenging to compute the lengths and set the bits.
     * The workaround is that we pre-compute the lengths and bitmaps for all possible combinations of telemetry insertions in the actions above and use a table to select the appropriate action */

    table update_bitmap_table {
        key = {
            meta.bit_flowsize: exact;
            meta.bit_latency: exact;
            meta.bit_loss: exact;
            meta.bit_jitter: exact;
            meta.bit_bandwidth: exact;
        }

        actions = {
            set_bitmap_0;
            set_bitmap_1;
            set_bitmap_2;
            set_bitmap_3;
            set_bitmap_4;
            set_bitmap_5;
            set_bitmap_6;
            set_bitmap_7;
            set_bitmap_8;
            set_bitmap_9;
            set_bitmap_10;
            set_bitmap_11;
            set_bitmap_12;
            set_bitmap_13;
            set_bitmap_14;
            set_bitmap_15;
            set_bitmap_16;
            set_bitmap_17;
            set_bitmap_18;
            set_bitmap_19;
            set_bitmap_20;
            set_bitmap_21;
            set_bitmap_22;
            set_bitmap_23;
            set_bitmap_24;
            set_bitmap_25;
            set_bitmap_26;
            set_bitmap_27;
            set_bitmap_28;
            set_bitmap_29;
            set_bitmap_30;
            set_bitmap_31;
            @defaultonly NoAction;
        }

        size = 32;
        const default_action = NoAction;

        const entries = {
            (0, 0, 0, 0, 0): set_bitmap_0();
            (0, 0, 0, 0, 1): set_bitmap_1();
            (0, 0, 0, 1, 0): set_bitmap_2();
            (0, 0, 0, 1, 1): set_bitmap_3();
            (0, 0, 1, 0, 0): set_bitmap_4();
            (0, 0, 1, 0, 1): set_bitmap_5();
            (0, 0, 1, 1, 0): set_bitmap_6();
            (0, 0, 1, 1, 1): set_bitmap_7();
            (0, 1, 0, 0, 0): set_bitmap_8();
            (0, 1, 0, 0, 1): set_bitmap_9();
            (0, 1, 0, 1, 0): set_bitmap_10();
            (0, 1, 0, 1, 1): set_bitmap_11();
            (0, 1, 1, 0, 0): set_bitmap_12();
            (0, 1, 1, 0, 1): set_bitmap_13();
            (0, 1, 1, 1, 0): set_bitmap_14();
            (0, 1, 1, 1, 1): set_bitmap_15();
            (1, 0, 0, 0, 0): set_bitmap_16();
            (1, 0, 0, 0, 1): set_bitmap_17();
            (1, 0, 0, 1, 0): set_bitmap_18();
            (1, 0, 0, 1, 1): set_bitmap_19();
            (1, 0, 1, 0, 0): set_bitmap_20();
            (1, 0, 1, 0, 1): set_bitmap_21();
            (1, 0, 1, 1, 0): set_bitmap_22();
            (1, 0, 1, 1, 1): set_bitmap_23();
            (1, 1, 0, 0, 0): set_bitmap_24();
            (1, 1, 0, 0, 1): set_bitmap_25();
            (1, 1, 0, 1, 0): set_bitmap_26();
            (1, 1, 0, 1, 1): set_bitmap_27();
            (1, 1, 1, 0, 0): set_bitmap_28();
            (1, 1, 1, 0, 1): set_bitmap_29();
            (1, 1, 1, 1, 0): set_bitmap_30();
            (1, 1, 1, 1, 1): set_bitmap_31();
        }
    }


   
    
    apply {

        /* If switch is the sink and it is a normal packet => we need to strip INT and send packet to destination
         * In this case, prepare header lengths (for use by INTSink) and return */
        if (meta.bridged_meta.is_sink == 1 && meta.bridged_meta.pkt_type == PKT_TYPE_NORMAL) {
            update_header_lengths();
            return; 
        }

        /* Shim is valid => we should do some INT processing */
        if (hdr.slicescope_shim.isValid()) {

            /*******************************************************************************************
            ************************** PER-HOP METADATA **************************************************
            ********************************************************************************************/

            /* Insert in any case; doesn't depend on selective INT logic */
            int_transit_per_hop_table.apply();

            /*******************************************************************************************
            ************************** KEY GENERATION **************************************************
            ********************************************************************************************/

            /* generate key from packet 
            * key = hash(slice_id, path, out_port)
            * For slice_id, use gtp-u source port i.e., udp source port. 
            */
            meta.key = hash_0.get({
                meta.bridged_meta.switch_id, /* needed for multi-hop emulation only */
                meta.bridged_meta.src_port,
                meta.prev_switch_id,
                eg_intr_md.egress_port
                }
            );

            /*******************************************************************************************
            ************************** HASH TABLE LOOKUP ***********************************************
            ********************************************************************************************/

            /*************************** WHICH ROW TO LOOKUP? ******************************************/
            /* d = 1 => lookup first row */

            /* compute bucket index in one-shot rather than hashing key 
            * this saves one stage in the pipeline 
            */
            meta.r1_index = hash_1.get({
                meta.bridged_meta.switch_id, /* needed for multi-hop emulation only */
                meta.bridged_meta.src_port,
                meta.prev_switch_id,
                eg_intr_md.egress_port
                }
            );

            /*************************** LOOKUP PREV HOP VALUES ******************************************/

            /* if packet contains prev hop value, lookup in packet */
            if (hdr.slicescope_path_wise_latency.isValid() && hdr.slicescope_path_wise_latency.e2h_latency > 0){
                lookup_latency_prev_hop_from_packet(meta.r1_index);
            } else {
                lookup_latency_prev_hop_from_hash_table(meta.r1_index);
            }


            /****************************************************************************************************
            ******************************* METRIC COMPUTATION **************************************************
            *****************************************************************************************************/

            /*************************** AUXILIARY METRICS ************************************************/
            compute_flow_size_emb_table.apply();
            compute_flow_size_prev_table.apply();

            /*************************** HOP METRICS COMPUTATION ******************************************/

            /* computes hop latency from device internal states
            * and stores it in meta.hop_latency
            */
            compute_hop_latency();

            /* Lookup hop_latency_emb needed for jitter computation. 
             * Should ideally go in lookup section, but since it does the update in one-shot,
             * depends on hop_latency being available */
            lookup_and_update_hop_latency(meta.r1_index);

            /* compute hop jitter using meta.hop_latency and meta.hop_latency_emb */
            compute_jitter();

            /* compute loss based on meta.flow_size_prev and meta.flow_size_emb */
            compute_loss_table.apply();
            store_loss_table.apply();  /* store hop loss for debugging purposes; not part of slicescope logic */

            /*************************** PATH METRICS COMPUTATION ******************************************/
            compute_latency_current();

            /****************************************************************************************************
            ******************************* SIGNIFICANT CHANGE COMPUTATION ***************************************
            *****************************************************************************************************/
            compute_latency_delta(meta.r1_index);


            /****************************************************************************************************
            ******************************* TELEMETRY DATA INSERTION ********************************************
            *****************************************************************************************************/

            int_transit_path_wise_table.apply(); /* add all the path-wise metrics */

            if (meta.latency_delta == 1) {
                insert_telemetry_latency();
            } else {
                remove_telemetry_latency();
            }

            /* update the bitmaps and the header lengths according 
             * to the telemetry information which has been added 
             */
            update_bitmap_table.apply();  

            /****************************************************************************************************
            ******************************* STATE UPDATE ********************************************************
            *****************************************************************************************************/


            update_header_lengths(); /* Should always be the last processing step */
        }

    }


}

#endif  /* _SLICESCOPE_ */