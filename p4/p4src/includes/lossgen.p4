#ifndef _LOSSGEN_
#define _LOSSGEN_
control IngressLossGen(
    inout my_ingress_headers_t hdr,
    inout my_ingress_metadata_t meta,
    in ingress_intrinsic_metadata_t ig_intr_md,
    in ingress_intrinsic_metadata_from_parser_t ig_prsr_md,
    inout ingress_intrinsic_metadata_for_deparser_t ig_dprsr_md,
    inout ingress_intrinsic_metadata_for_tm_t ig_tm_md) {

    Register<register_entry_t, register_index_t>(1, REGISTER_VALUE) loss_gen_register;
    RegisterAction<register_entry_t,register_index_t,register_entry_t> (loss_gen_register) loss_gen_register_action = {
        void apply(inout register_entry_t value, out register_entry_t read_value) {
            read_value = value;
            if (value > DROP_COUNTER) {
                value = 0; /* reset counter */
            } else {
                value = value + 1; /* increment counter */
            }
        }
    };


    apply {

        /* Loss generator for experiments - controlled using DROP_SIMULATION
         * Drop packet every DROP_COUNTER + 1 packets at s2
         */
        if (meta.bridged_meta.switch_id == 2) {
            register_entry_t drop_counter = loss_gen_register_action.execute(0);
            if (drop_counter > DROP_COUNTER) {
                ig_dprsr_md.drop_ctl = 1;
            }
        }
    }

}

#endif /* _LOSSGEN_ */