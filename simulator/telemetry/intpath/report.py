from simulator.core.packet import Packet
from simulator.telemetry.headers import SlicescopeHopStack


class INTPathReport:
    num_reports = 1

    def __init__(self, packet: Packet):
        self.report_id = INTPathReport.num_reports
        INTPathReport.num_reports += 1
        self.name = f"r{self.report_id} ({packet.name})"
        self.packet = packet
        self.path = self.extract_path(packet)

    def __repr__(self):
        return f"{self.name}"

    def extract_path(self, packet: Packet):
        per_hop_stack = packet.headers.get(SlicescopeHopStack.__name__)
        if per_hop_stack:
            return "".join(hop.node for hop in per_hop_stack.stack)
        return ""
