import networkx as nx


def get_closest_dst(topo, link: tuple[str, str]):
    """
    Get the closest destination host which uses specified link.
    Args:
        topo: Topo object
        link: tuple[str, str]: link tuple
    Returns:
        str: closest destination host
    """
    a, b = link
    closest_dst = None
    shortest_path_length = float("inf")

    for dst in topo.dst_hosts:
        try:
            path = nx.shortest_path(topo.G, a, dst)
            if (a, b) in zip(path, path[1:]):  # Check if the path includes the link (a, b)
                path_length = nx.shortest_path_length(topo.G, source=a, target=dst)
                if path_length < shortest_path_length:
                    shortest_path_length = path_length
                    closest_dst = dst
        except nx.NetworkXNoPath:
            print(f"No path between {a} and {dst}")

    return closest_dst
