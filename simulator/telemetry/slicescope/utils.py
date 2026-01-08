
def create_initial_deltas_for_each_slice(slices, initial_deltas):
    """
    Create initial deltas for each slice by copying the initial deltas for the slice type.
    """
    deltas = {}  # slice -> metric -> delta
    for slice_name, slice in slices.items():
        slice_type = slice.type
        slice_deltas = initial_deltas.get(slice_type, {})
        deltas[slice_name] = slice_deltas.copy()
    return deltas
    
    