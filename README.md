# SliceScope

Code for our SIGMETRICS 2026 paper: Dynamic SLA-aware Network Slice Monitoring.

This repository contains:

- A discrete-event simulator used for evaluation
- A P4 data-plane implementation targeting Tofino and associated telemetry collector

## Repository Overview
The repository is organized as follows:

```
.
├── simulator/         # SliceScope simulator (SimPy-based)
│   ├── config.py       # Workload, topology, and SLA configuration
│   └── ...
│
├── p4/                   # Tofino source code
│   ├── p4src/               # P4 source (telemetry primitives, INT)
│   ├── bfrt_controller/     # Runtime control logic (BF Runtime wrapper)
│   └── collector/           # Telemetry collector
│
├── example.sh          # Minimal end-to-end simulator example
│── run.sh              # SliceScope simulator with small demo workload
├── requirements.txt    # Python dependencies
└── README.md
```

## Getting Started (Simulator)

### 1. Install dependencies
We recommend using a virtual environment and installing dependencies.
```
pip install -r requirements.txt
```
**Note**: The SliceScope optimizer relies on [Gurobi](https://www.gurobi.com/solutions/gurobi-optimizer/) for solving the optimization problem.
A valid Gurobi license is required for large workloads.

### 2. Run a minimal example

```
./example.sh
```
This will run an simple example showing working of the simulator with a linear topology of two switches and two hosts.

### 3. Run SliceScope demo
```
./run.sh
```

This will run SliceScope with a small demo workload. Relevant settings can be changed in `simulator/config.py`.

p4 code was compiled using BF SDE 9.9.0 on UfiSpace S9180-32X switch based on Tofino 1. Note that compilation scripts are platform dependent and are provided by vendor.

## P4 Implementation

We include a P4_16 implementation of SliceScope that was tested on a UfiSpace S9180-32X switch (Intel Tofino 1) using BF SDE 9.9.0. The P4 program was compiled using vendor-provided build scripts. The accompanying control scripts (`p4src/control.py`) are specific to our experimental testbed and are provided primarily for reference. To emulate a multi-hop topology, we used external loopback connections between ports (see [tofino-connections](images/tofino-connections.png)).

Users wishing to deploy SliceScope on real hardware should expect to adapt the build process, control scripts, and runtime configuration to match their target platform and environment.


## Publication
Slicescope will be presented at SIGMETRICS 2026. Please refer to the following paper for details.

- [Preprint](https://arxiv.org/pdf/2512.12123)



# Reference 

```
@article{slicescope2026,
  title={Dynamic SLA-aware Network Slice Monitoring},
  author={Niloy Saha, Mina Tahmasbi Arashloo, Nashid Shahriar, and Raouf Boutaba},
  booktitle={SIGMETRICS 2026},
  year={2026}
}
```
