from simulator.core.flow import Flow
from simulator.core.slice import Slice


def periodic_queue_tracker(env, switches, queue_timeline, interval=0.001):
    """
    Periodically track the queue sizes and queuing delays of the switches in the network.
    Args:
        env (simpy.Environment): the simulation environment
        switches (List[Switch]): a list of switches in the network
        queue_timeline (Dict[str, Dict[float, Dict[str, Any]]]): the queue timeline
        interval (float): the tracking interval
    """
    while True:
        current_time = env.now
        for switch in switches:
            for port in switch.ports.values():
                port_stats = queue_timeline.setdefault(port.name, {})
                port_stats.setdefault(current_time, {})
                port_stats[current_time]["queue_packets"] = port.queue_packets
                port_stats[current_time]["queue_size"] = port.queue_size
                port_stats[current_time]["queue_delay"] = port.queue_delay

        yield env.timeout(interval)


def periodic_active_flows_tracker(env, items, load_timeline, interval=1e-3):
    """
    Periodically track the number of active flows in the network.

    Args:
        env (simpy.Environment): The simulation environment.
        items (dict): A dictionary of either Slice objects (each containing flows) or Flow objects.
        load_timeline (dict): A dictionary to store the number of active flows over time.
        interval (float): The time interval (in seconds) between checks.
    """
    while True:
        if isinstance(next(iter(items.values())), Slice):
            active_flows = sum(flow.is_active() for slice in items.values() for flow in slice.flows)
        elif isinstance(next(iter(items.values())), Flow):
            active_flows = sum(flow.is_active() for flow in items.values())
        else:
            raise TypeError("Unsupported item type in dictionary: expected Slice or Flow.")

        load_timeline[env.now] = active_flows
        yield env.timeout(interval)


def periodic_network_load_tracker(env, items, load_timeline, interval=1e-3):
    """
    Periodically track the total network load by summing the loads of all active flows.

    Args:
        env (simpy.Environment): The simulation environment.
        items (dict): A dictionary of either Slice objects (each containing flows) or Flow objects.
        load_timeline (dict): A dictionary to store the total network load over time.
        interval (float): The time interval (in seconds) between checks.
    """
    while True:
        if isinstance(next(iter(items.values())), Slice):
            total_load = sum(flow.load for slice in items.values() for flow in slice.flows if flow.is_active())
        elif isinstance(next(iter(items.values())), Flow):
            total_load = sum(flow.load for flow in items.values() if flow.is_active())
        else:
            raise TypeError("Unsupported item type in dictionary: expected Slice or Flow.")

        load_timeline[env.now] = total_load
        yield env.timeout(interval)
