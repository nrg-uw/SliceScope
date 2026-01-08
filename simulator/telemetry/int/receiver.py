import logging
from simulator.core.receiver import BaseReceiver
import simulator.config as cfg
from simulator.telemetry.int.headers import VanillaINTPerHopStack

logger = logging.getLogger("intsim." + __package__)


class VanillaINTReport:
    num_reports = 1

    def __init__(self, packet):
        self.report_id = VanillaINTReport.num_reports
        VanillaINTReport.num_reports += 1
        self.name = f"r{self.report_id} ({packet.name})"
        self.packet = packet
        self.path = self.extract_path(packet)

    def __repr__(self):
        return f"{self.name}"

    def extract_path(self, packet):
        per_hop_stack = packet.headers.get(VanillaINTPerHopStack.__name__)
        if per_hop_stack:
            return "".join(hop.node for hop in per_hop_stack.stack)
        return ""


class VanillaINTReceiver(BaseReceiver):
    def __init__(self, env, host, collector):
        super().__init__(env, f"{host.name}", "INTRCVR")
        self.host = host
        self.collector = collector

    def receive(self):
        """Process to receive host packets and log the reception"""
        while True:
            packet = yield self.get()
            flow = packet.flow
            if cfg.DEBUG:
                logger.debug(f"{self} received {packet}")

            report = VanillaINTReport(packet)
            self.collector.put(report)

    def get_stats(self, verbose=False):
        pass
