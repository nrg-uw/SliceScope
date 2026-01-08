import os
import pickle
import simulator.utils.timeline_utils as tu
import simulator.utils.format_utils as fmt

def load_experiment_data(experiment_dir, filename):
    filepath = os.path.join(f"data/{experiment_dir}", filename)
    with open(filepath, "rb") as f:
        return pickle.load(f)


def dump_experiment_data(data, experiment_dir, filename):
    filepath = os.path.join(experiment_dir, filename)
    if not os.path.exists(experiment_dir):
        os.makedirs(experiment_dir)
    with open(f"{filepath}", "wb") as f:
        pickle.dump(data, f)
