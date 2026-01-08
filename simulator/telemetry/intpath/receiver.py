"""
Receiver module for INT telemetry data, installed at each host.
Creates INT reports and sends them to the collector.
Should actually be installed at sink switches, but for simplicity, we install it at hosts.
"""

import logging

import simulator.config as cfg
from simulator.core.receiver import BaseReceiver
from .report import INTPathReport

logger = logging.getLogger("intsim." + __package__)


class INTPathReceiver(BaseReceiver):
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

            report = INTPathReport(packet)
            self.collector.put(report)

    def get_stats(self, verbose=False):
        pass
