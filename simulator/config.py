WORKLOADS = {
    "BAL": {
        "SLICE_TYPE_PROBABILITIES": {
            "eMBB": 0.33,
            "URLLC": 0.33,
            "mMTC": 0.33,
            "eMBB-LLC": 0.0,
        },
    },
    "SPS": {
        "SLICE_TYPE_PROBABILITIES": {
            "eMBB": 0.2,
            "URLLC": 0.6,
            "mMTC": 0.2,
            "eMBB-LLC": 0.0,
        },
    },
    "LPS": {
        "SLICE_TYPE_PROBABILITIES": {
            "eMBB": 0.6,
            "URLLC": 0.2,
            "mMTC": 0.2,
            "eMBB-LLC": 0.0,
        },
    },
    "TEST": {
        "SIM_TIME_SECONDS": 3,
        "NUM_SLICES": 3,
        "SLICE_TYPE_PROBABILITIES": {
            "eMBB": 0.3,
            "URLLC": 0.4,
            "mMTC": 0.3,
            "eMBB-LLC": 0.0,
        },
        "DEBUG": False,
        "STORE_DIFFS": False,
        "MAX_PACKETS_PER_FLOW": 5,
    },
    "DEMO": {
        "SIM_TIME_SECONDS": 5,
        "NUM_SLICES": 10,
        "SLICE_TYPE_PROBABILITIES": {
            "eMBB": 0.3,
            "URLLC": 0.4,
            "mMTC": 0.3,
            "eMBB-LLC": 0.0,
        },
        "DEBUG": False,
        "STORE_DIFFS": False,
        "MAX_PACKETS_PER_FLOW": None,
    },
}

################# SIMULATION  SETTINGS #################
RANDOM_SEED = 13
SWITCH_PROCESSING_TIME = 370e-9  # ~370 ns from Tofino observations
PORT_BUFFER_SIZE = 22e6  # 22 Mbytes (https://people.ucsc.edu/~warner/buffer.html)
LINK_BANDWIDTH = 1.0e9  # change appropriate to TRAFFIC_SCALE setting
LINK_DELAY = 0  # 5us per km of fiber (https://opg.optica.org/jocn/fulltext.cfm?uri=jocn-9-2-172&id=357824)
PROPAGATION_DELAY_TN = (
    0.75e-3  # https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=9964110
)
LINK_LOSS = 0
TOTAL_HEADER_SIZE = 14 + 20 + 8  # bytes, Ethernet (14) + IP (20) + UDP (8)
SLICE_PRIORITIES = True  # enable priority queueing in ports
TOPOLOGY = "Metro"  # "Italia" or "Metro"

################# COLLECTOR SETTINGS #################
# improve performance
MAX_PACKETS_PER_SLICE = 100000  # pre-allocate arrays in collector
SLIDING_WINDOW_SIZE = 5000  # pre-allocate arrays in collector; packets per slice

############## WORKLOAD SETTINGS ############################
SIM_TIME_SECONDS = 30
DEBUG = False
STORE_DIFFS = False
TRAFFIC_SCALE = 0.1
SCALE_FACTOR = 0.1  # 0.1 for 10% of the traffic; 1.0 for 100% of the traffic
NUM_SLICES = 150
SLICE_ARRIVAL_RATE = 100  # slices/second
SLICE_DURATION = 20
SLICE_DURATION_CONTINUOUS = True  # toggle continuous slice duration
MAX_FLOWS_PER_SLICE = 1  # single flow considers aggregated traffic in the slice model
MAX_PACKETS_PER_FLOW = None
SLICE_TYPE_PROBABILITIES = {"eMBB": 0.33, "URLLC": 0.33, "mMTC": 0.33}
TABLE_MISS = True  # toggle table-miss mechanism

############# TELEMETRY SETTINGS #############################
BITMAP_SIZE_BYTES = 0.5  # 4 bits for 3 metrics and 1 auxiliary bit
HOP_METADATA_SIZE_BITS = 10 + 3  # NodeID (10 bits) + Flags (3 bits)
HOP_METADATA_SIZE_BYTES = HOP_METADATA_SIZE_BITS / 8  # 1.625 bytes
FIXED_TELEMETRY_SIZE_BYTES = BITMAP_SIZE_BYTES + HOP_METADATA_SIZE_BYTES  # 2.125 bytes
METRIC_LIST = ["latency", "loss", "jitter"]
NUM_METRICS = 3  # 3 metrics + 1 auxiliary
MAX_OVERHEAD_PER_PACKET = 35.625  # bytes/ metric
BUDGET_FACTOR = 0.5
METRIC_SIZE_BYTES = 4

################# BENCHMARK SETTINGS #################
TRACE_HOP_LATENCY = False  # enable hop latency tracing for INTPath
TRACE_E2E_LATENCY = False  # enable end-to-end latency tracing for Slicescope

############# DELTA SETTINGS #############################
import numpy as np

delta_ranges = {}
delta_ranges["latency"] = {
    "URLLC": np.linspace(0.0, 10e-6, 30),  # 1 us to 10 us
    "eMBB": np.linspace(0.0, 10e-6, 30),
    "mMTC": np.linspace(0.0, 10e-6, 30),
}
delta_ranges["jitter"] = {
    "URLLC": np.linspace(0.0, 10e-6, 30),
    "eMBB": np.linspace(0.0, 10e-6, 30),
    "mMTC": np.linspace(0.0, 10e-6, 30),
}
delta_ranges["loss"] = {
    "URLLC": np.linspace(0.0, 10e-6, 30),
    "eMBB": np.linspace(0.0, 10e-6, 30),
    "mMTC": np.linspace(0.0, 10e-6, 30),
}

############# ERROR TOLERANCE SETTINGS #############################
slices = ["URLLC", "eMBB", "mMTC"]
metrics = ["latency", "jitter", "loss"]
error_tolerances = {metric: {s: 5 for s in slices} for metric in metrics}
