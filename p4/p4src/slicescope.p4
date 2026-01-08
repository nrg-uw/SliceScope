#include <core.p4>
#include <tna.p4>

#include "includes/defines.p4"
#include "includes/headers.p4"
#include "includes/util.p4"
#include "includes/parser.p4"
#include "includes/forward.p4"
#include "includes/dmac.p4"
#include "includes/int.p4"
#include "includes/checksum.p4"
#include "includes/lossgen.p4"
#include "slicescope/control.p4"

/*************************************************************************
 **************  I N G R E S S   P R O C E S S I N G   *******************
 *************************************************************************/

/***********************  P A R S E R  **************************/
parser IngressParser(
    packet_in pkt,
    out my_ingress_headers_t hdr,
    out my_ingress_metadata_t meta,
    out ingress_intrinsic_metadata_t ig_intr_md) {

    TofinoIngressParser() tofino_parser;
    IntIngressParser() int_parser;

    state start {
        tofino_parser.apply(pkt, ig_intr_md);
        int_parser.apply(pkt, hdr, meta, ig_intr_md);
        transition accept;
    }
}

/***************** M A T C H - A C T I O N  *********************/

control Ingress(
    inout my_ingress_headers_t hdr,
    inout my_ingress_metadata_t meta,
    in ingress_intrinsic_metadata_t ig_intr_md,
    in ingress_intrinsic_metadata_from_parser_t ig_prsr_md,
    inout ingress_intrinsic_metadata_for_deparser_t ig_dprsr_md,
    inout ingress_intrinsic_metadata_for_tm_t ig_tm_md) {

    action set_normal_packet() {
        meta.bridged_meta.setValid();
        meta.bridged_meta.pkt_type = PKT_TYPE_NORMAL;
    }

    /* should be called after forwarding decision is made 
     * and int source/sink decision has been made 
     */
    action set_int_metadata() {
        meta.bridged_meta.ingress_tstamp = ig_intr_md.ingress_mac_tstamp;
        meta.bridged_meta.ingress_port = (bit<16>) ig_intr_md.ingress_port;
        meta.bridged_meta.egress_port = (bit<16>) ig_tm_md.ucast_egress_port;
    }

    apply {
        set_normal_packet();
        if (hdr.ipv4.isValid()) {
            Forward.apply(hdr, meta, ig_intr_md, ig_prsr_md, ig_dprsr_md, ig_tm_md);
            IntSourceSink.apply(hdr, meta, ig_intr_md, ig_prsr_md, ig_dprsr_md, ig_tm_md);
            IntSource.apply(hdr, meta, ig_intr_md, ig_prsr_md, ig_dprsr_md, ig_tm_md);
            set_int_metadata();

            if (DROP_SIMULATION == 1){
                IngressLossGen.apply(hdr, meta, ig_intr_md, ig_prsr_md, ig_dprsr_md, ig_tm_md);
            }
            
        } else {
            Dmac.apply(hdr, meta, ig_intr_md, ig_prsr_md, ig_dprsr_md, ig_tm_md);
        }
    }
}

/*********************  D E P A R S E R  ************************/

control IngressDeparser(
    packet_out pkt,
    inout my_ingress_headers_t hdr,
    in my_ingress_metadata_t meta,
    in ingress_intrinsic_metadata_for_deparser_t ig_dprsr_md) {

    Mirror() mirror;

    apply {

        if (ig_dprsr_md.mirror_type == MIRROR_TYPE_I2E) {
            /* Note: Have to use meta.pkt_type here rather than PKT_TYPE_MIRROR
             * else compliler complains about non-zero constant type in parser 
             */
            mirror.emit<mirror_bridged_metadata_t>(
                meta.mirror_session_id, {
                    meta.pkt_type, /* pkt_type = PKT_TYPE_MIRROR */
                    meta.bridged_meta.src_port,
                    meta.bridged_meta.dst_port,
                    meta.bridged_meta.switch_id,
                    meta.bridged_meta.new_bytes,
                    meta.bridged_meta.new_words,
                    meta.bridged_meta.is_source,
                    meta.bridged_meta.is_sink,
                    meta.bridged_meta._pad1,
                    meta.bridged_meta.int_shim_len,
                    meta.bridged_meta.int_length_bytes,
                    meta.bridged_meta.ingress_tstamp,
                    meta.bridged_meta.ingress_port,
                    meta.bridged_meta.egress_port,
                    meta.bridged_meta.sink_reporting_port,
                    meta.bridged_meta._pad2
                }
            );
        }


        pkt.emit(meta.bridged_meta); /* bridge header */
        pkt.emit(hdr);  /* standard headers */


    }
}

/*************************************************************************
 ****************  E G R E S S   P R O C E S S I N G   *******************
 *************************************************************************/

/***********************  P A R S E R  **************************/
parser EgressParser(
    packet_in pkt,
    out my_egress_headers_t hdr,
    out my_egress_metadata_t meta,
    out egress_intrinsic_metadata_t eg_intr_md) {

    TofinoEgressParser() tofino_parser;
    IntEgressParser() int_parser;

    state start {
        tofino_parser.apply(pkt, eg_intr_md);
        int_parser.apply(pkt, hdr, meta, eg_intr_md);
        transition accept;
    }
}

/***************** M A T C H - A C T I O N  *********************/

control Egress(
    inout my_egress_headers_t hdr,
    inout my_egress_metadata_t meta,
    in egress_intrinsic_metadata_t eg_intr_md,
    in egress_intrinsic_metadata_from_parser_t eg_prsr_md,
    inout egress_intrinsic_metadata_for_deparser_t eg_dprsr_md,
    inout egress_intrinsic_metadata_for_output_port_t eg_oport_md) {

    apply {

        IntEgressPrecompute.apply(hdr, meta, eg_intr_md, eg_prsr_md, eg_dprsr_md, eg_oport_md);

        SlicescopeControl.apply(hdr, meta, eg_intr_md, eg_prsr_md, eg_dprsr_md, eg_oport_md);

        IntTransit.apply(hdr, meta, eg_intr_md, eg_prsr_md, eg_dprsr_md, eg_oport_md);
        IntReport.apply(hdr, meta, eg_intr_md, eg_prsr_md, eg_dprsr_md, eg_oport_md);
        IntSink.apply(hdr, meta, eg_intr_md, eg_prsr_md, eg_dprsr_md, eg_oport_md);
        
        
    }
}

/*********************  D E P A R S E R  ************************/
control EgressDeparser(
    packet_out pkt,
    inout my_egress_headers_t hdr,
    in my_egress_metadata_t meta,
    in egress_intrinsic_metadata_for_deparser_t eg_dprsr_md) {

    apply {
        ComputeIpv4Checksum.apply(hdr);

        /* report headers */
        pkt.emit(hdr.report_ethernet);
        pkt.emit(hdr.report_ipv4);
        pkt.emit(hdr.report_udp);
        pkt.emit(hdr.slicescope_report);

        /* standard headers */
        pkt.emit(hdr.ethernet);
        pkt.emit(hdr.ipv4);
        pkt.emit(hdr.tcp);
        pkt.emit(hdr.udp);

        /* INT headers */
        pkt.emit(hdr.slicescope_shim);
        pkt.emit(hdr.slicescope_per_hop);
        pkt.emit(hdr.slicescope_per_hop_stack);
        pkt.emit(hdr.slicescope_intermediate_flowsize);
        pkt.emit(hdr.slicescope_path_wise_latency);
        pkt.emit(hdr.slicescope_path_wise_loss);
        pkt.emit(hdr.slicescope_path_wise_jitter);
        pkt.emit(hdr.slicescope_path_wise_bandwidth);
    }
}

/*************************************************************************
 ************************ FINAL ASSEMBLY *********************************
**************************************************************************/

Pipeline(
    IngressParser(),
    Ingress(),
    IngressDeparser(),
    EgressParser(),
    Egress(),
    EgressDeparser()
) pipe;

Switch(pipe) main;