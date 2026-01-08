import simulator.config as cfg

def apply_workload_settings(workload_name):
    """updated the global config variables according to the chosen workload"""
    if workload_name not in cfg.WORKLOADS:
        raise ValueError(f"Invalid workload: {workload_name}")

    workload = cfg.WORKLOADS[workload_name]
    for key, value in workload.items():
        setattr(cfg, key, value)