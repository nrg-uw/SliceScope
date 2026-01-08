#ifndef _DMAC_
#define _DMAC_

control Dmac(
    inout my_ingress_headers_t hdr,
    inout my_ingress_metadata_t meta,
    in ingress_intrinsic_metadata_t ig_intr_md,
    in ingress_intrinsic_metadata_from_parser_t ig_prsr_md,
    inout ingress_intrinsic_metadata_for_deparser_t ig_dprsr_md,
    inout ingress_intrinsic_metadata_for_tm_t ig_tm_md) {

    action set_mcast_grp(MulticastGroupId_t mcast_grp) {
        ig_tm_md.mcast_grp_a = mcast_grp;
        ig_tm_md.bypass_egress = 1;
    }

    table broadcast_table {
        key = {
            ig_intr_md.ingress_port: exact;
        }

        actions = {
            set_mcast_grp;
            @defaultonly NoAction;
        }
        size = BROADCAST_TABLE_SIZE;
        default_action = NoAction;
    }
    

    apply {
        broadcast_table.apply();
        
    }

}

#endif /* _DMAC_ */