import csv

trace_log_file = None
trace_writer = None


def trace_hop_latency(packet, switch_name, timestamp, hop_latency):

    # don't trace mock packets
    mock_packet = packet.tags.get("mock_packet")
    if mock_packet:
        return

    global trace_log_file, trace_writer
    if trace_log_file is None:
        trace_log_file = open("data/trace_hop_latencies.csv", "w", newline="")
        trace_writer = csv.writer(trace_log_file)

        trace_writer.writerow(["packet_id", "timestamp", "switch", "hop_latency", "slice", "slice_type"])

    slice = packet.tags.get("slice", None)
    slice_type = packet.tags.get("slice_type", "unknown")
    trace_writer.writerow([packet.name, timestamp, switch_name, hop_latency, slice, slice_type])
