from tabulate import tabulate
from natsort import natsorted
import numpy as np


def format_bytes(size_bytes):
    """
    Convert a byte value to a more readable format (KB, MB, GB, TB).
    """
    if size_bytes >= 1e12:
        return f"{size_bytes / 1e12:.2f} TB"
    elif size_bytes >= 1e9:
        return f"{size_bytes / 1e9:.2f} GB"
    elif size_bytes >= 1e6:
        return f"{size_bytes / 1e6:.2f} MB"
    elif size_bytes >= 1e3:
        return f"{size_bytes / 1e3:.2f} KB"
    else:
        return f"{size_bytes:.2f}  B"


def format_seconds(delay):
    """
    Convert a value in seconds to a more readable format (ms, us, ns).
    """
    if delay >= 1:
        return f"{delay:.2f}  s"
    elif delay >= 1e-3:
        return f"{delay * 1e3:.2f} ms"
    elif delay >= 1e-6:
        return f"{delay * 1e6:.2f} µs"
    elif delay >= 1e-9:
        return f"{delay * 1e9:.2f} ns"
    else:
        return f"{delay * 1e12:.2f} ps"


def format_rate(rate):
    """
    Convert a rate value to a more readable format (bps, Kbps, Mbps, Gbps).
    """
    if rate >= 1e9:
        return f"{rate / 1e9:.2f} Gbps"
    elif rate >= 1e6:
        return f"{rate / 1e6:.2f} Mbps"
    elif rate >= 1e3:
        return f"{rate / 1e3:.2f} Kbps"
    else:
        return f"{rate:.2f}  bps"


def format_percent(loss_rate):
    """
    Convert a loss rate value to a more readable format (%).
    Loss rate is a value between 0 and 1.
    """
    return f"{loss_rate * 100:.2f} %"


def format_float64(value):
    """Convert a numpy.float64 value to a float and round to 2 decimal places."""
    return round(float(value), 2)


def format_count(value):
    """Convert large count values to a more readable format (K, M, B, T)."""
    if value >= 1e12:
        return f"{value / 1e12:.2f} T"
    elif value >= 1e9:
        return f"{value / 1e9:.2f} B"
    elif value >= 1e6:
        return f"{value / 1e6:.2f} M"
    elif value >= 1e3:
        return f"{value / 1e3:.2f} K"
    else:
        return f"{value:.2f}"


def format_switch_stats(stats_dict):
    """
    Format the stats of a switch.
    """
    table_data = []
    for switch, stats in natsorted(stats_dict.items()):
        rx_packets = stats.get("rx_packets", 0)
        tx_packets = stats.get("tx_packets", 0)
        drop_packets = stats.get("drop_packets", 0)
        rx_bytes = stats.get("rx_bytes", 0)
        tx_bytes = stats.get("tx_bytes", 0)

        rx_bytes = format_bytes(rx_bytes)
        tx_bytes = format_bytes(tx_bytes)

        table_data.append(
            [switch, rx_packets, tx_packets, drop_packets, rx_bytes, tx_bytes]
        )

    headers = [
        "Switch",
        "Rx Packets",
        "Tx Packets",
        "Drop Packets",
        "Rx Bytes",
        "Tx Bytes",
    ]
    aligns = ["left", "right", "right", "right", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


def format_flow_receiver_stats(stats_dict):
    table_data = []
    for receiver, stats in natsorted(stats_dict.items()):
        if stats:
            rx_packets = stats.get("rx_packets", 0)
            rx_bytes = stats.get("rx_bytes", 0)
            loss_bytes = stats.get("loss_bytes", 0)
            data_rate = stats.get("data_rate", 0)
            mean_delay = stats.get("mean_delay", 0)
            max_delay = stats.get("max_delay", 0)
            mean_jitter = stats.get("mean_jitter", 0)
            max_jitter = stats.get("max_jitter", 0)
            packet_loss = stats.get("packet_loss_rate", 0)

            rx_bytes = format_bytes(rx_bytes)
            loss_bytes = format_bytes(loss_bytes)
            data_rate = format_rate(data_rate)
            mean_delay = format_seconds(mean_delay)
            max_delay = format_seconds(max_delay)
            mean_jitter = format_seconds(mean_jitter)
            max_jitter = format_seconds(max_jitter)
            packet_loss = format_percent(packet_loss)

            table_data.append(
                [
                    receiver,
                    rx_packets,
                    rx_bytes,
                    loss_bytes,
                    data_rate,
                    mean_delay,
                    max_delay,
                    mean_jitter,
                    max_jitter,
                    packet_loss,
                ]
            )
        else:
            pass

    headers = [
        "Receiver",
        "Rx Packets",
        "Rx Bytes",
        "Loss Bytes",
        "Rate",
        "Mean Delay",
        "Max Delay",
        "Mean Jitter",
        "Max Jitter",
        "Loss",
    ]
    align = [
        "left",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
    ]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=align
    )


def format_slice_receiver_stats(stats_dict):
    table_data = []
    for receiver, stats in natsorted(stats_dict.items()):
        if stats:
            slice_type = stats.get("type", "Unknown")
            pkt_size = stats.get("pkt_size", 0)
            rx_packets = stats.get("rx_packets", 0)
            rx_bytes = stats.get("rx_bytes", 0)
            loss_bytes = stats.get("loss_bytes", 0)
            data_rate = stats.get("data_rate", 0)
            mean_delay = stats.get("mean_delay", 0)
            max_delay = stats.get("max_delay", 0)
            mean_jitter = stats.get("mean_jitter", 0)
            max_jitter = stats.get("max_jitter", 0)
            packet_loss = stats.get("packet_loss_rate", 0)

            pkt_size = format_bytes(pkt_size)
            rx_bytes = format_bytes(rx_bytes)
            loss_bytes = format_bytes(loss_bytes)
            data_rate = format_rate(data_rate)
            mean_delay = format_seconds(mean_delay)
            max_delay = format_seconds(max_delay)
            mean_jitter = format_seconds(mean_jitter)
            max_jitter = format_seconds(max_jitter)
            packet_loss = format_percent(packet_loss)

            table_data.append(
                [
                    receiver,
                    slice_type,
                    pkt_size,
                    rx_packets,
                    rx_bytes,
                    loss_bytes,
                    data_rate,
                    mean_delay,
                    max_delay,
                    mean_jitter,
                    max_jitter,
                    packet_loss,
                ]
            )
        else:
            pass

    headers = [
        "Receiver",
        "Type",
        "Pkt. Size",
        "Rx Packets",
        "Rx Bytes",
        "Loss Bytes",
        "Rate",
        "Mean Delay",
        "Max Delay",
        "Mean Jitter",
        "Max Jitter",
        "Loss",
    ]
    align = [
        "left",
        "left",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
    ]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=align
    )


def format_host_receiver_stats(stats_dict):
    """
    Format the stats of a receiver host.
    """
    table_data = []
    for receiver, stats in natsorted(stats_dict.items()):
        if stats is None:
            rx_packets = 0
            rx_bytes = 0
        else:
            rx_packets = stats.get("rx_packets", 0)
            rx_bytes = stats.get("rx_bytes", 0)

        rx_bytes = format_bytes(rx_bytes)
        table_data.append([receiver, rx_packets, rx_bytes])

    headers = ["Receiver", "Rx Packets", "Rx Bytes"]
    aligns = ["left", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


def format_flow_stats(stats_dict):
    table_data = []
    for flow, stats in natsorted(stats_dict.items()):
        if stats:
            duration = stats["duration"]
            data_rate = stats["data_rate"]
            tx_packets = stats["tx_packets"]
            tx_bytes = stats["tx_bytes"]
            max_load = stats.get("max_load", 0)

            duration = format_seconds(duration)
            data_rate = format_rate(data_rate)
            tx_bytes = format_bytes(tx_bytes)
            max_load = format_rate(max_load)

            table_data.append(
                [flow, duration, data_rate, tx_packets, tx_bytes, max_load]
            )
        else:
            pass

    headers = ["Flow", "Duration", "Data Rate", "Tx Packets", "Tx Bytes", "Max Load"]
    align = ["left", "right", "right", "right", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=align
    )


def format_slice_stats(stats_dict):
    table_data = []
    for slice, stats in natsorted(stats_dict.items()):
        if stats:
            duration = stats["duration"]
            data_rate = stats["data_rate"]
            tx_packets = stats["tx_packets"]
            tx_bytes = stats["tx_bytes"]
            max_load = stats.get("max_load", 0)
            slice_type = stats.get("type", "Unknown")
            pkt_size = stats.get("pkt_size", 0)

            duration = format_seconds(duration)
            data_rate = format_rate(data_rate)
            tx_bytes = format_bytes(tx_bytes)
            max_load = format_rate(max_load)
            pkt_size = format_bytes(pkt_size)

            table_data.append(
                [
                    slice,
                    slice_type,
                    pkt_size,
                    duration,
                    data_rate,
                    tx_packets,
                    tx_bytes,
                    max_load,
                ]
            )
        else:
            pass

    headers = [
        "Slice",
        "Type",
        "Pkt. Size",
        "Duration",
        "Data Rate",
        "Tx Packets",
        "Tx Bytes",
        "Max Load",
    ]
    align = ["left", "left", "right", "right", "right", "right", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=align
    )


def format_per_flow_paths(paths):
    """
    Format the paths taken by each packet for each flow.
    """
    table_data = []
    for packet_name, path in paths:
        table_data.append([packet_name, path])

    headers = ["Packet", "Path"]
    aligns = ["left", "left"]
    return tabulate(table_data, headers=headers, tablefmt="pretty", colalign=aligns)


def format_timeline_queue_stats(queue_stats):
    """
    Format the timeline of queuing delays.
    Args:
        queue_stats: a dictionary of queue stats for each port
    """
    if not queue_stats:
        return "No queuing stats to display."

    table_data = []
    for port_name, stats in queue_stats.items():
        if stats:

            min_packets = stats.get("min_packets", 0)
            max_packets = stats.get("max_packets", 0)
            avg_packets = stats.get("avg_packets", 0)

            min_size = stats.get("min_size", 0)
            max_size = stats.get("max_size", 0)
            avg_size = stats.get("avg_size", 0)

            min_delay = stats.get("min_delay", 0)
            max_delay = stats.get("max_delay", 0)
            avg_delay = stats.get("avg_delay", 0)

            min_delay = format_seconds(min_delay)
            max_delay = format_seconds(max_delay)
            avg_delay = format_seconds(avg_delay)

            min_size = format_bytes(min_size)
            max_size = format_bytes(max_size)
            avg_size = format_bytes(avg_size)

            avg_packets = format_float64(avg_packets)

            table_data.append(
                [
                    port_name,
                    min_packets,
                    max_packets,
                    avg_packets,
                    min_size,
                    max_size,
                    avg_size,
                    min_delay,
                    max_delay,
                    avg_delay,
                ]
            )

        else:
            pass

    headers = [
        "Port",
        "Min Pkts",
        "Max Pkts",
        "Avg Pkts",
        "Min Size",
        "Max Size",
        "Avg Size",
        "Min Delay",
        "Max Delay",
        "Avg Delay",
    ]
    aligns = [
        "left",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
    ]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


def format_timeline_network_load(network_load):
    """
    Format the timeline of network load.
    Args:
        network_load: a dictionary of network load stats
    """
    table_data = []
    min_load = network_load.get("min_load", 0)
    max_load = network_load.get("max_load", 0)
    avg_load = network_load.get("avg_load", 0)

    min_load = format_rate(min_load)
    max_load = format_rate(max_load)
    avg_load = format_rate(avg_load)

    table_data.append([min_load, max_load, avg_load])
    headers = ["Min Load", "Max Load", "Avg Load"]
    aligns = ["right", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


def format_timeline_hop_latency_stats(hop_latency_stats):
    """
    Format the timeline of hop latency stats.
    Args:
        hop_latency_stats: a dictionary of hop latency stats
    """
    if not hop_latency_stats:
        return "No hop latency stats to display."

    table_data = []
    for port_name, stats in hop_latency_stats.items():
        if stats:
            min_latency = stats.get("min_latency", 0)
            max_latency = stats.get("max_latency", 0)
            avg_latency = stats.get("avg_latency", 0)
            num_records = stats.get("num_records", 0)

            min_latency = format_seconds(min_latency)
            max_latency = format_seconds(max_latency)
            avg_latency = format_seconds(avg_latency)
            num_records = format_count(num_records)

            table_data.append(
                [port_name, min_latency, max_latency, avg_latency, num_records]
            )
        else:
            pass

    headers = ["Port", "Min Latency", "Max Latency", "Avg Latency", "Records"]
    aligns = ["left", "right", "right", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


def format_slicescope_stats(stats):
    reports_per_slice = stats.get("reports_per_slice", {})
    inferred_fields_per_slice = stats.get("inferred_fields_per_slice", {})
    mock_reports_per_slice = stats.get("mock_reports_per_slice", {})
    slice_types = stats.get("type", {})
    packet_sizes = stats.get("pkt_size", {})

    table_data = []
    for slice_name in natsorted(reports_per_slice):
        report_count = reports_per_slice[slice_name]
        latency_inferred = inferred_fields_per_slice[slice_name].get("latency", 0)
        loss_inferred = inferred_fields_per_slice[slice_name].get("loss", 0)
        jitter_inferred = inferred_fields_per_slice[slice_name].get("jitter", 0)
        mock_report_count = mock_reports_per_slice.get(slice_name, 0)
        slice_type = slice_types.get(slice_name, "Unknown")
        pkt_size = packet_sizes.get(slice_name, 0)
        pkt_size = format_bytes(pkt_size)

        # Calculate percentages
        latency_percent = (
            (latency_inferred / report_count) * 100 if report_count > 0 else 0
        )
        loss_percent = (loss_inferred / report_count) * 100 if report_count > 0 else 0
        jitter_percent = (
            (jitter_inferred / report_count) * 100 if report_count > 0 else 0
        )

        # Format the inferred values with percentages
        latency_str = f"{latency_inferred} ({latency_percent:.2f}%)"
        loss_str = f"{loss_inferred} ({loss_percent:.2f}%)"
        jitter_str = f"{jitter_inferred} ({jitter_percent:.2f}%)"

        table_data.append(
            [
                slice_name,
                slice_type,
                pkt_size,
                report_count,
                latency_str,
                loss_str,
                jitter_str,
                mock_report_count,
            ]
        )

    headers = [
        "Slice",
        "Type",
        "Pkt. Size",
        "Reports",
        "Lat Infr",
        "Loss Infr",
        "Jit Infr",
        "Mock Reports",
    ]
    aligns = ["left", "left", "right", "right", "right", "right", "right", "right"]
    return tabulate(table_data, headers=headers, tablefmt="pretty", colalign=aligns)


def format_inferring_collector_stats(stats, by_slices=False, detailed_view=False):
    if not stats:
        return "No INT stats to display."

    item_header = "Slice" if by_slices else "Flow"
    rx_packets_dict = stats.get("rx_packets", {})
    rx_bytes_dict = stats.get("rx_bytes", {})
    rx_packets_dict_mock = stats.get("rx_packets_mock", {})
    rx_bytes_dict_mock = stats.get("rx_bytes_mock", {})
    slice_type_dict = stats.get("type", {})
    packet_size_dict = stats.get("pkt_size", {})

    inferred_fields_count = stats.get("inferred_fields_count", {})
    inferred_fields_count_mock = stats.get("inferred_fields_count_mock", {})

    # Separate tables: Basic Info and Inferred Fields
    basic_table_data = []
    inferred_table_data = []

    for key in natsorted(rx_packets_dict):
        rx_packets = rx_packets_dict.get(key, 0)
        rx_bytes = rx_bytes_dict.get(key, 0)
        rx_bytes = format_bytes(rx_bytes)
        rx_packets_mock = rx_packets_dict_mock.get(key, 0)
        rx_bytes_mock = rx_bytes_dict_mock.get(key, 0)
        rx_bytes_mock = format_bytes(rx_bytes_mock)

        latency_inferred = inferred_fields_count.get(key, {}).get("latency", 0)
        loss_inferred = inferred_fields_count.get(key, {}).get("loss", 0)
        jitter_inferred = inferred_fields_count.get(key, {}).get("jitter", 0)

        latency_inferred_mock = inferred_fields_count_mock.get(key, {}).get(
            "latency", 0
        )
        loss_inferred_mock = inferred_fields_count_mock.get(key, {}).get("loss", 0)
        jitter_inferred_mock = inferred_fields_count_mock.get(key, {}).get("jitter", 0)

        latency_percent = (latency_inferred / rx_packets) * 100 if rx_packets > 0 else 0
        loss_percent = (loss_inferred / rx_packets) * 100 if rx_packets > 0 else 0
        jitter_percent = (jitter_inferred / rx_packets) * 100 if rx_packets > 0 else 0

        latency_percent_mock = (
            (latency_inferred_mock / rx_packets_mock) * 100
            if rx_packets_mock > 0
            else 0
        )
        loss_percent_mock = (
            (loss_inferred_mock / rx_packets_mock) * 100 if rx_packets_mock > 0 else 0
        )
        jitter_percent_mock = (
            (jitter_inferred_mock / rx_packets_mock) * 100 if rx_packets_mock > 0 else 0
        )

        slice_type = slice_type_dict.get(key, "default")
        pkt_size = packet_size_dict.get(key, 0)
        pkt_size = format_bytes(pkt_size)
        basic_table_data.append(
            [
                key,
                slice_type,
                pkt_size,
                rx_packets,
                rx_packets_mock,
                rx_bytes,
                rx_bytes_mock,
            ]
        )

        inferred_table_data.append(
            [
                key,
                slice_type,
                pkt_size,
                f"{latency_inferred} ({latency_percent:.2f}%)",
                f"{latency_inferred_mock} ({latency_percent_mock:.2f}%)",
                f"{loss_inferred} ({loss_percent:.2f}%)",
                f"{loss_inferred_mock} ({loss_percent_mock:.2f}%)",
                f"{jitter_inferred} ({jitter_percent:.2f}%)",
                f"{jitter_inferred_mock} ({jitter_percent_mock:.2f}%)",
            ]
        )

    # Define headers and alignments for basic info
    basic_headers = [
        f"{item_header}",
        "Type",
        "Pkt. Size",
        "Rx Pkts.",
        "Rx Pkts. Mock",
        "Rx Bytes",
        "Rx Bytes Mock",
    ]
    basic_aligns = ["left", "left", "right", "right", "right", "right", "right"]

    # Define headers and alignments for inferred fields
    inferred_headers = [
        f"{item_header}",
        "Type",
        "Pkt. Size",
        "Lat Infr",
        "Lat Infr Mock",
        "Loss Infr",
        "Loss Infr Mock",
        "Jit Infr",
        "Jit Infr Mock",
    ]
    inferred_aligns = [
        "left",
        "left",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
    ]

    # Build tables
    basic_info_table = tabulate(
        basic_table_data,
        headers=basic_headers,
        tablefmt="pretty",
        floatfmt=".2f",
        colalign=basic_aligns,
    )
    inferred_fields_table = tabulate(
        inferred_table_data,
        headers=inferred_headers,
        tablefmt="pretty",
        floatfmt=".2f",
        colalign=inferred_aligns,
    )

    # Return concatenated tables
    if detailed_view:
        return basic_info_table + "\n\n" + inferred_fields_table
    else:
        return basic_info_table


def format_collector_stats(stats, by_slices=False):
    if not stats:
        return "No INT stats to display."

    item_header = "Slice" if by_slices else "Flow"
    rx_packets_dict = stats.get("rx_packets", {})
    rx_bytes_dict = stats.get("rx_bytes", {})
    rx_packets_dict_mock = stats.get("rx_packets_mock", {})
    rx_bytes_dict_mock = stats.get("rx_bytes_mock", {})
    slice_type_dict = stats.get("type", {})
    packet_size_dict = stats.get("pkt_size", {})

    table_data = []
    for key in natsorted(rx_packets_dict):
        rx_packets = rx_packets_dict.get(key, 0)
        rx_bytes = rx_bytes_dict.get(key, 0)
        rx_bytes = format_bytes(rx_bytes)
        rx_packets_mock = rx_packets_dict_mock.get(key, 0)
        rx_bytes_mock = rx_bytes_dict_mock.get(key, 0)
        rx_bytes_mock = format_bytes(rx_bytes_mock)
        if by_slices:
            slice_type = slice_type_dict.get(key, "Unknown")
            pkt_size = packet_size_dict.get(key, 0)
            pkt_size = format_bytes(pkt_size)
            table_data.append(
                [
                    key,
                    slice_type,
                    pkt_size,
                    rx_packets,
                    rx_packets_mock,
                    rx_bytes,
                    rx_bytes_mock,
                ]
            )
        else:
            table_data.append(
                [key, rx_packets, rx_packets_mock, rx_bytes, rx_bytes_mock]
            )

    if by_slices:
        headers = [
            f"{item_header}",
            "Type",
            "Pkt. Size",
            "Rx Pkts.",
            "Rx Pkts. Mock",
            "Rx Bytes",
            "Rx Bytes Mock",
        ]
        aligns = ["left", "left", "right", "right", "right", "right", "right"]
    else:
        headers = [
            f"{item_header}",
            "Rx Pkts.",
            "Rx Pkts. Mock",
            "Rx Bytes",
            "Rx Bytes Mock",
        ]
        aligns = ["left", "right", "right", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


from tabulate import tabulate
from natsort import natsorted


def format_timeline_stats(stats, by_slices=False, show_none_counts=False):
    if not stats:
        return "No timeline stats to display."

    item_header = "Slice" if by_slices else "Flow"

    primary_table_data = []
    none_table_data = []

    for item_name in natsorted(stats):
        latency_stats = stats[item_name].get("latency", {})
        loss_stats = stats[item_name].get("loss", {})
        jitter_stats = stats[item_name].get("jitter", {})

        # Extract latency, loss, and jitter stats
        latency_min = format_seconds(latency_stats.get("min", 0))
        latency_max = format_seconds(latency_stats.get("max", 0))
        latency_avg = format_seconds(latency_stats.get("avg", 0))
        latency_none = latency_stats.get("none_count", 0)

        # loss_min = format_bytes(loss_stats.get("min", 0))
        # loss_max = format_bytes(loss_stats.get("max", 0))
        # loss_avg = format_bytes(loss_stats.get("avg", 0))
        loss_min = format_percent(loss_stats.get("min", 0))
        loss_max = format_percent(loss_stats.get("max", 0))
        loss_avg = format_percent(loss_stats.get("avg", 0))
        loss_none = loss_stats.get("none_count", 0)

        jitter_min = format_seconds(jitter_stats.get("min", 0))
        jitter_max = format_seconds(jitter_stats.get("max", 0))
        jitter_avg = format_seconds(jitter_stats.get("avg", 0))
        jitter_none = jitter_stats.get("none_count", 0)

        slice_type = stats[item_name].get("type", "default")
        pkt_size = stats[item_name].get("pkt_size", 0)
        pkt_size = format_bytes(pkt_size)

        # Append primary stats (excluding None counts) to the main table
        primary_table_data.append(
            [
                item_name,
                slice_type,
                pkt_size,
                latency_min,
                latency_max,
                latency_avg,
                loss_min,
                loss_max,
                loss_avg,
                jitter_min,
                jitter_max,
                jitter_avg,
            ]
        )

        # Append None counts to the separate table
        none_table_data.append(
            [
                item_name,
                slice_type,
                pkt_size,
                latency_none,
                loss_none,
                jitter_none,
            ]
        )

    # Define headers and alignments for the main table
    primary_headers = [
        f"{item_header}",
        "Type",
        "Pkt. Size",
        "Lat Min",
        "Lat Max",
        "Lat Avg",
        "Loss Min",
        "Loss Max",
        "Loss Avg",
        "Jit Min",
        "Jit Max",
        "Jit Avg",
    ]

    primary_aligns = [
        "left",
        "left",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
        "right",
    ]

    # Define headers and alignments for the None count table
    none_headers = [
        f"{item_header}",
        "Type",
        "Pkt. Size",
        "Lat None",
        "Loss None",
        "Jit None",
    ]

    none_aligns = [
        "left",
        "left",
        "right",
        "right",
        "right",
        "right",
    ]

    # Format the tables using tabulate
    primary_table = tabulate(
        primary_table_data,
        headers=primary_headers,
        tablefmt="pretty",
        floatfmt=".2f",
        colalign=primary_aligns,
    )
    none_table = tabulate(
        none_table_data,
        headers=none_headers,
        tablefmt="pretty",
        floatfmt=".2f",
        colalign=none_aligns,
    )

    if show_none_counts:
        return primary_table + "\n\n" + none_table
    else:
        return primary_table


def format_overhead_stats(stats, by_slices=False):
    if not stats:
        return "No overhead stats to display."

    item_header = "Slice" if by_slices else "Flow"

    table_data = []
    for item_name, overhead in natsorted(stats.items()):
        percent = overhead["percent"]
        bytes = overhead["bytes"]

        if by_slices:
            slice_type = overhead.get("type", "Unknown")
            pkt_size = overhead.get("pkt_size", 0)
            pkt_size = format_bytes(pkt_size)

        percent = format_percent(percent)
        bytes = format_bytes(bytes)

        if by_slices:
            table_data.append([item_name, slice_type, pkt_size, percent, bytes])
        else:
            table_data.append([item_name, percent, bytes])

    if by_slices:
        headers = [
            f"{item_header}",
            "Type",
            "Pkt. Size",
            "Overhead (%)",
            "Overhead (Bytes)",
        ]
        aligns = ["left", "left", "right", "right", "right"]
    else:
        headers = [f"{item_header}", "Overhead (%)", "Overhead (Bytes)"]
        aligns = ["left", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


def format_error_stats(stats, by_slices=False):
    if not stats:
        return "No error stats to display. Is mock mode enabled?"

    item_header = "Slice" if by_slices else "Flow"
    table_data = []
    for item_name, error_stats in natsorted(stats.items()):

        if by_slices:
            slice_type = error_stats.get("type", "Unknown")
            pkt_size = error_stats.get("pkt_size", 0)
            pkt_size = format_bytes(pkt_size)

        latency_stats = error_stats.get("latency", {})
        loss_stats = error_stats.get("loss", {})
        jitter_stats = error_stats.get("jitter", {})

        latency_mean = latency_stats.get("mean", 0)
        latency_std = latency_stats.get("std", 0)

        loss_mean = loss_stats.get("mean", 0)
        loss_std = loss_stats.get("std", 0)

        jitter_mean = jitter_stats.get("mean", 0)
        jitter_std = jitter_stats.get("std", 0)

        latency_mean = format_seconds(latency_mean)
        latency_std = format_seconds(latency_std)

        loss_mean = format_bytes(loss_mean)
        loss_std = format_bytes(loss_std)

        jitter_mean = format_seconds(jitter_mean)
        jitter_std = format_seconds(jitter_std)

        if by_slices:
            table_data.append(
                [
                    item_name,
                    slice_type,
                    pkt_size,
                    latency_mean,
                    latency_std,
                    loss_mean,
                    loss_std,
                    jitter_mean,
                    jitter_std,
                ]
            )
        else:
            table_data.append(
                [
                    item_name,
                    latency_mean,
                    latency_std,
                    loss_mean,
                    loss_std,
                    jitter_mean,
                    jitter_std,
                ]
            )

    if by_slices:
        headers = [
            f"{item_header}",
            "Type",
            "Pkt. Size",
            "Lat Mean",
            "Lat Std.",
            "Loss Mean",
            "Loss Std.",
            "Jit Mean",
            "Jit Std.",
        ]
        aligns = [
            "left",
            "left",
            "right",
            "right",
            "right",
            "right",
            "right",
            "right",
            "right",
        ]
    else:
        headers = [
            f"{item_header}",
            "Lat Mean",
            "Lat Std.",
            "Loss Mean",
            "Loss Std.",
            "Jit Mean",
            "Jit Std.",
        ]
        aligns = ["left", "right", "right", "right", "right", "right", "right"]
    return tabulate(
        table_data, headers=headers, tablefmt="pretty", floatfmt=".2f", colalign=aligns
    )


def format_switch_diff_stats(switch, metric="latency"):
    """Check if the d(t) of each switch is correct when maintaining running stats"""
    slicescope_egress_processor = switch.egress_processors[0]
    switch_stats_processor = slicescope_egress_processor.stats_processor
    diff_stats = switch_stats_processor.diff_stats
    diff_timeline = switch_stats_processor.diff_storage

    table = []
    for slice_name in diff_stats:
        metric_mean = (
            np.mean(diff_timeline[slice_name][metric])
            if diff_timeline[slice_name][metric]
            else None
        )
        metric_variance = (
            np.var(diff_timeline[slice_name][metric])
            if diff_timeline[slice_name][metric]
            else None
        )

        metric_mean_from_stats = diff_stats[slice_name][metric]["mean"]
        metric_variance_from_stats = diff_stats[slice_name][metric]["variance"]
        metric_count = diff_stats[slice_name][metric]["count"]

        table.append(
            [
                slice_name,
                metric_mean,
                metric_mean_from_stats,
                metric_variance,
                metric_variance_from_stats,
                metric_count,
            ]
        )

    headers = [
        "Slice",
        "Mean (Diffs)",
        "Mean (Stats)",
        "Variance (Diffs)",
        "Variance (Stats)",
        "Count",
    ]
    return tabulate(table, headers=headers, tablefmt="pretty")
