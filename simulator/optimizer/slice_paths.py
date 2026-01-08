import pickle
import re

def get_paths_for_slice(slice_name, slice_paths):
    """Get a list of paths (and path weights) for a given slice."""

    def path_str_to_list(path_str):
        """ 's5s10s11s13s15' -> ['s5', 's10', 's11', 's13', 's15']"""
        return re.findall(r"s\d+", path_str)

    def get_path_weights(packet_counts_per_path):
        """Get the relative weights for each path (e.g., 0.25, 0.75)"""
        total_packets = sum(packet_counts_per_path)
        if total_packets == 0:
            return [0] * len(packet_counts_per_path)  # Handle case where sum is 0
        return [count / total_packets for count in packet_counts_per_path]

    paths_str = list(slice_paths[slice_name].keys())
    paths = map(path_str_to_list, paths_str)
    weights = get_path_weights(slice_paths[slice_name].values())
    return list(paths), weights


def get_average_hops_for_slice(slice_name, slice_paths):
    """Get the average number of hops for a given slice."""
    paths, weights = get_paths_for_slice(slice_name, slice_paths)
    return sum([len(path) * weight for path, weight in zip(paths, weights)])


if __name__ == "__main__":
    slice_paths = pickle.load(open('data/slice_paths.pkl', 'rb'))
    print(slice_paths)

    paths, weights = get_paths_for_slice("slice3", slice_paths)
    print(paths, weights)

    avg_hops = get_average_hops_for_slice("slice3", slice_paths)
    print(avg_hops)
