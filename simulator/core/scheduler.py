from abc import ABC, abstractmethod
from simpy.events import AnyOf
import simpy

import logging
import simulator.config as cfg

logger = logging.getLogger("intsim." + __name__)

class Scheduler(ABC):
    """
    Abstract Scheduler class.
    """

    def __init__(self, env, port):
        self.env = env
        self.port = port

    @abstractmethod
    def put(self, packet):
        pass

    @abstractmethod
    def get(self):
        pass

    @abstractmethod
    def get_queue_size(self, **kwargs):
        pass

    @abstractmethod
    def get_queue_packets(self, **kwargs):
        pass

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.port})"


class SimpleScheduler(Scheduler):
    """
    Simple First-Come, First-Served (FCFS) Scheduler.
    Serves packets in the order they arrive, without considering priorities.
    """

    def __init__(self, env, port):
        super().__init__(env, port)
        self.env = env
        self.queue = simpy.Store(env)
        self.total_queue_packets = 0
        self.total_queue_size = 0.0  # in bytes

    def put(self, packet):
        """
        Add a packet to the scheduler's queue.

        :param packet: Packet object
        """
        self.queue.put(packet)
        self.total_queue_packets += 1
        self.total_queue_size += packet.size + cfg.TOTAL_HEADER_SIZE

    def get(self):
        """Get the next packet from the scheduler."""
        packet = yield self.queue.get()
        self.total_queue_packets -= 1
        self.total_queue_size -= packet.size + cfg.TOTAL_HEADER_SIZE
        if cfg.DEBUG: logger.debug(f"Got {packet} from queue at {self.env.now}")
        return packet

    def get_queue_size(self, **kwargs):
        return self.total_queue_size

    def get_queue_packets(self, **kwargs):
        return self.total_queue_packets


class WRRScheduler(Scheduler):
    """
    Weighted Round Robin Scheduler
    Queues are implemented using SimPy's Store data structure.

    Maintain separate queues for each priority type. When a packet arrives, add it to the corresponding queue.
    When a packet is requested, choose a queue based on the weights and get the next packet from that queue.
    Note: This does not build up a queue in the SimPy store, but rather in the scheduler itself.
    """

    def __init__(self, env, port, weights=None):
        """
        Initialize the scheduler with weights for each priority type.

        :param env: SimPy Environment object
        :param store: SimPy Store object to store packets
        :param weights: Dictionary of weights for each priority
        """
        super().__init__(env, port)
        self.env = env
        self.weights = weights if weights else {"high": 6, "medium": 3, "low": 1}
        self.priorities = ["high", "medium", "low"]
        self.queues = {priority: simpy.Store(env) for priority in self.priorities}
        self.priority_index = 0
        self.current_priority = self.priorities[self.priority_index]
        self.selection_counts = {priority: 0 for priority in self.priorities}
        self.total_queue_packets = {priority: 0 for priority in self.priorities}
        self.total_queue_size = {priority: 0.0 for priority in self.priorities}  # in bytes

    def put(self, packet):
        """
        Add a packet to the scheduler. Add it to the corresponding queue based on its priority.

        :param packet: Packet object
        """
        priority = packet.tags.get("priority", "low")  # default to low priority
        self.queues[priority].put(packet)  # add packet to type queue
        self.total_queue_packets[priority] += 1
        self.total_queue_size[priority] += packet.size + cfg.TOTAL_HEADER_SIZE

    def get(self):
        """Get the next packet from the scheduler."""
        packet = None
        # check each queue based on priority from high to low
        for i in range(len(self.priorities)):
            temp_priority = self.priorities[(self.priority_index + i) % len(self.priorities)]
            if len(self.queues[temp_priority].items) > 0:
                # this won't block because there's at least one packet
                packet = yield self.queues[temp_priority].get()
                self.total_queue_packets[temp_priority] -= 1
                self.total_queue_size[temp_priority] -= packet.size + cfg.TOTAL_HEADER_SIZE
                self.selection_counts[temp_priority] += 1
                self.current_priority = temp_priority
                break

        # if no packets are available, wait for any new packet (i.e., in any queue)
        if packet is None:
            events = [queue.get() for queue in self.queues.values()]
            result = yield AnyOf(self.env, events)  # will block until any event fires

            # find out which queue had a packet
            for i, event in enumerate(events):
                if event in result.events:
                    self.current_priority = self.priorities[i]
                    packet = event.value
                    self.total_queue_packets[self.current_priority] -= 1
                    self.total_queue_size[self.current_priority] -= packet.size + cfg.TOTAL_HEADER_SIZE  # type: ignore
                    self.selection_counts[self.current_priority] += 1
                else:
                    event.cancel()  # cancel events that did not fire

        # if we have selected the current queue enough times based on its weight, move to the next queue
        if self.selection_counts[self.current_priority] >= self.weights[self.current_priority]:
            self.selection_counts[self.current_priority] = 0  # reset selection count
            self.priority_index = (self.priority_index + 1) % len(self.priorities)
            self.current_priority = self.priorities[self.priority_index]

        return packet

    def get_queue_size(self, **kwargs):
        priority = kwargs.get("priority", "low")
        return self.total_queue_size[priority]

    def get_queue_packets(self, **kwargs):
        priority = kwargs.get("priority", "low")
        return self.total_queue_packets[priority]
