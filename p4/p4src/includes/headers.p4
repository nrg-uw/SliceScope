#ifndef _HEADERS_
#define _HEADERS_

// Ethernet header definition
header ethernet_h {
    mac_addr_t src_addr;
    mac_addr_t dst_addr;
    ether_type_t ether_type;
}

// IPv4 header definition
header ipv4_h {
    bit<4>   version;
    bit<4>   ihl;
    bit<6>   dscp;
    bit<2>   ecn;
    bit<16>  total_len;
    bit<16>  identification;
    bit<3>   flags;
    bit<13>  frag_offset;
    bit<8>   ttl;
    bit<8>   protocol;
    bit<16>  hdr_checksum;
    ipv4_addr_t  src_addr;
    ipv4_addr_t  dst_addr;
}

header tcp_h {
    bit<16> src_port;
    bit<16> dst_port;
    bit<32> seq_no;
    bit<32> ack_no;
    bit<4>  data_offset;
    bit<3>  res;
    bit<3>  ecn;
    bit<6>  ctrl;
    bit<16> window;
    bit<16> checksum;
    bit<16> urgent_ptr;
}

header udp_h {
    bit<16> src_port;
    bit<16> dst_port;
    bit<16> length_;
    bit<16> checksum;
}

/* Slicescope shim header - 5 bytes */
header slicescope_shim_h {
    bit<6>  dscp;
    bit<2>  _pad1;
    bit<8>  hop_count;
    bit<16>  total_length_bytes;
    bit<8>  bitmap;
}

/* Per-hop INT metadata - 3 bytes */
header slicescope_per_hop_h {
    bit<16> node_id;
    bit<1> high_delay;
    bit<1> high_loss;
    bit<1> high_jitter;
    bit<5> _pad;
}

/* Intermediate INT metadata - 4 bytes 
 * Used for computing state 
 */
header slicescope_intermediate_flowsize_h {
    bit<32> flow_size;
}

/* Path-wise INT metadata - 4 bytes each */
header slicescope_path_wise_latency_h {
    bit<32> e2h_latency;
}

header slicescope_path_wise_loss_h {
    bit<32> e2h_loss;
}

header slicescope_path_wise_jitter_h {
    int<32> e2h_jitter;
}

header slicescope_path_wise_bandwidth_h {
    bit<32> e2h_bandwidth;
}


/* Variable length intermediate-data stack 
 * Can be 0 - 32 bits
 */
header slicescope_intermediate_stack_h {
    varbit<32> data;
}

/* Variable length per-hop stack 
 * Each hop is 3 bytes (24 bits)
 * Support a max of 10 hops for now
 */
header slicescope_per_hop_stack_h {
    varbit<240> data; 
}

/* Variable length path-wise stack
 * Can be 0 - 128 bits 
 */
header slicescope_path_wise_stack_h {
    varbit<128> data;
}

/* Ingress header */
struct my_ingress_headers_t {
    /* Standard headers */
    ethernet_h ethernet;
    ipv4_h ipv4;
    tcp_h tcp;
    udp_h udp;

    /* Slicescope header */
    slicescope_shim_h slicescope_shim;

    /* Slicescope data */
    slicescope_per_hop_stack_h slicescope_per_hop_stack;
    slicescope_intermediate_flowsize_h slicescope_intermediate_flowsize;
    slicescope_path_wise_latency_h slicescope_path_wise_latency;
    slicescope_path_wise_loss_h slicescope_path_wise_loss;
    slicescope_path_wise_jitter_h slicescope_path_wise_jitter;
    slicescope_path_wise_bandwidth_h slicescope_path_wise_bandwidth;
}

/* Bridge metadata - 25 bytes */
header mirror_bridged_metadata_t {
    pkt_type_t pkt_type;  /* 8 bits */
    bit<16> src_port;
    bit<16> dst_port;
    switch_id_t switch_id;
    bit<16> new_bytes;
    bit<8>  new_words;
    bit<1> is_source;
    bit<1> is_sink;
    bit<6> _pad1;
    bit<8> int_shim_len;  // in 4-byte words
    bit<16> int_length_bytes;
    bit<48> ingress_tstamp;
    bit<16> ingress_port;
    bit<16> egress_port;
    bit<9> sink_reporting_port; // port the int report is sent to
    bit<7> _pad2;
    
}

/* 11 bytes */
header slicescope_report_h {
    bit<8> length_bytes;
    bit<32> seq_no;
    bit<48> timestamp;

}

/* Ingress metadata header */
struct my_ingress_metadata_t {
    mirror_bridged_metadata_t bridged_meta;
    MirrorId_t mirror_session_id;
    pkt_type_t pkt_type;
}

/* Egress header */
struct my_egress_headers_t {
    /* Standard headers */
    ethernet_h ethernet;
    ipv4_h ipv4;
    tcp_h tcp;
    udp_h udp;

    /* Slicescope header */
    slicescope_shim_h slicescope_shim;

    /* Slicescope data */
    slicescope_per_hop_h slicescope_per_hop;
    slicescope_per_hop_stack_h slicescope_per_hop_stack;
    slicescope_intermediate_flowsize_h slicescope_intermediate_flowsize;
    slicescope_path_wise_latency_h slicescope_path_wise_latency;
    slicescope_path_wise_loss_h slicescope_path_wise_loss;
    slicescope_path_wise_jitter_h slicescope_path_wise_jitter;
    slicescope_path_wise_bandwidth_h slicescope_path_wise_bandwidth;

    /* Slicescope report headers */
    ethernet_h                report_ethernet;
    ipv4_h                    report_ipv4;
    udp_h                     report_udp;
    slicescope_report_h       slicescope_report;
}

struct bandwidth_pair_t {
    bit<32> flow_size_last;
    bit<32> time_last;
}

struct latency_pair_t {
    int<32> first;
    int<32> second;
}

/* Egress metadata header */
struct my_egress_metadata_t {
    mirror_bridged_metadata_t bridged_meta;
    bit<32> hop_latency;
    bit<32> hop_latency_emb;
    bit<32> flow_size_prev;
    bit<32> flow_size_emb;
    bit<32> flow_size_sent;
    bit<32> loss;
    int<32> jitter;
    bit<32> delta_flow_size;
    bit<32> delta_time;
    bit<32> bandwidth;
    bit<16> int_length_bytes_egress;  /* INT length when it hits the egress pipeline; computed by parser + precompute */
    bit<16> ipv4_length_bytes_original;
    bit<16> udp_length_bytes_original;
    bit<16> udp_payload_length_bytes;

    /* bitmap bits*/
    bit<1> bit_flowsize;
    bit<1> bit_latency;
    bit<1> bit_loss;
    bit<1> bit_jitter;
    bit<1> bit_bandwidth;

    /* testing */
    switch_id_t prev_switch_id;
    bit<16> key;  /* Support upto a 2^16 keys */

    /* hash table row lookup 
     * set bit 1 if key matched in row
     */
    bit<1> bit_r1;
    bit<1> bit_r2;
    register_index_t r1_index;
    register_index_t r2_index;
    register_index_t chosen_index;

    int<32> latency_prev_hop;
    int<32> latency_curr;
    bit<1> latency_delta;
    int<32> latency_theshold;

}

/* Struct to extract prev hop for key extraction 
 * Extract the prev hop depending on the number of hops 
 */
struct slicescope_hop_stack_holder_1 {
    bit<16> node_id;
    bit<8> _pad2;
}

struct slicescope_hop_stack_holder_2 {
    bit<24> _pad1;
    bit<16> node_id;
    bit<8> _pad2;
}

struct slicescope_hop_stack_holder_3 {
    bit<48> _pad1;
    bit<16> node_id;
    bit<8> _pad2;
}

struct slicescope_hop_stack_holder_4 {
    bit<72> _pad1;
    bit<16> node_id;
    bit<8> _pad2;
}

struct slicescope_hop_stack_holder_5 {
    bit<72> _pad1;
    bit<16> node_id;
    bit<8> _pad2;
}

struct slicescope_hop_stack_holder_6 {
    bit<96> _pad1;
    bit<16> node_id;
    bit<8> _pad2;
}



#endif /* _HEADERS_ */