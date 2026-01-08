import numpy as np


def interpolate_hop_latency_values(load_times, hop_latency_times, hop_latency_values, debug=False):
    """
    Interpolate the hop latencies to match the load times.
    """
    if not load_times or not hop_latency_values:
        return []

    interpolated_hop_values = np.interp(load_times, hop_latency_times, hop_latency_values)
    if debug:
        print(
            f"Datapoints: load={len(load_times)}, hop={len(hop_latency_times)}, interp={len(interpolated_hop_values)}"
        )
    return interpolated_hop_values


def create_periodic_hop_latency_timeline(load_timeline, hop_latency_timeline):
    """
    Create a periodic hop latency timeline by interpolating the hop latencies to match the load times.
    """
    hop_latency_timeline_interp = {}
    for port_name in hop_latency_timeline.keys():
        load_times = sorted(load_timeline.keys())
        hop_times = sorted(hop_latency_timeline[port_name].keys())
        hop_values = [hop_latency_timeline[port_name][time] for time in hop_times]
        hop_values_interp = interpolate_hop_latency_values(load_times, hop_times, hop_values)
        hop_latency_timeline_interp[port_name] = dict(zip(load_times, hop_values_interp))

    return hop_latency_timeline_interp
