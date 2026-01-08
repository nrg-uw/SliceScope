#ifndef _DEFINES_
#define _DEFINES_


typedef bit<48> mac_addr_t;
typedef bit<32> ipv4_addr_t;
typedef bit<8> switch_id_t;

enum bit<16> ether_type_t {
    IPV4 = 0x0800,
    ARP  = 0x0806,
    TPID = 0x8100,
    IPV6 = 0x86DD,
    MPLS = 0x8847
}

enum bit<8> ip_protocol_t {
    ICMP = 0x01,
    TCP  = 0x06,
    UDP  = 0x11
}

#define IPV4_HOST_TABLE_SIZE 256
#define DMAC_TABLE_SIZE 256
#define BROADCAST_TABLE_SIZE 256
#define MAX_PORTS 255
#define INT_HEADER_LEN_WORD 3  /* INT shim header + INT metadata header */
#define INT_HEADER_LEN 12 /* INT shim header + INT metadata header length in bytes */
#define INT_HOP_METADATA_LEN_WORD 3 /* INT hop metadata length in words */
#define INT_MAX_HOPS 8 /* Maximum number of hops in the INT header */
#define INT_SOURCE_SINK_TABLE_SIZE 16
#define INT_SOURCE_TABLE_SIZE 64
#define INT_TRANSIT_TABLE_SIZE 64
#define INT_SINK_TABLE_SIZE 64

// defines int header length
const bit<4> INT_REPORT_HEADER_LEN_WORDS = 4;
const bit<4> INT_REPORT_VERSION = 1;

typedef bit<8>  pkt_type_t;
const pkt_type_t PKT_TYPE_DEFAULT = 0;
const pkt_type_t PKT_TYPE_NORMAL = 1;
const pkt_type_t PKT_TYPE_MIRROR = 2;

typedef bit<3> mirror_type_t;
const mirror_type_t MIRROR_TYPE_I2E = 1;
const mirror_type_t MIRROR_TYPE_E2E = 2;

#define SLICESCOPE_HEADER_LEN 5 /* bytes */
#define SLICESCOPE_REPORT_HEADER_LEN 11  /* bytes */
#define SLICESCOPE_PER_HOP_LEN 3  /* bytes */

/******** INT DEFINITIONS **********/
enum bit<6> ip_dscp_t {
    INT = 0x17,
    SLICESCOPE = 0x18
}

/******** REGISTER SIZING **********/
#define REGISTER_INDEX_WIDTH 5  /* index I*/
#define REGISTER_ENTRY_WIDTH 32  /* type T */
#define REGISTER_SIZE 32  /* number of buckets */

typedef bit<REGISTER_INDEX_WIDTH> register_index_t;
typedef bit<REGISTER_ENTRY_WIDTH> register_entry_t;
const register_index_t REGISTER_INDEX = 0x01;  /* default index */
const register_entry_t REGISTER_VALUE = 0x00000000; /* 32w0 */

/******** EXPERIMENTAL PARAMS **********/
/* drop packet after this many packets 
 * used for simulating packet loss 
 */
#define DROP_COUNTER 3
#define DROP_SIMULATION 0


/******** DELTA PARAMS ************/
#define LATENCY_DELTA 5  /* ns */

#endif /* _DEFINES_ */