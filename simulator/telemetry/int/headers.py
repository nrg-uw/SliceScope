class VanillaINTPerHopHeader:
    def __init__(self):
        self.size = 13.25  # bytes
        self.node = ""  # 10 bits = 1.25 bytes

        # 4 bytes x 3 metrics = 12 bytes of telemetry
        self.latency = 0.0
        self.loss = 0.0
        self.jitter = 0.0

    def get_size(self):
        return self.size

    def __repr__(self):
        components = [f"node={self.node}", f"latency={self.latency}", f"loss={self.loss}", f"jitter={self.jitter}"]
        return f"HopHeader({', '.join(components)})"


class VanillaINTPerHopStack:
    """
    VanillaINT per hop stack
    self.stack: list[VanillaINTPerHopHeader]
    """

    def __init__(self):
        self.stack: list[VanillaINTPerHopHeader] = []
        self.total_size = 0  # Maintain the running total size

    def add_header(self, header):
        self.stack.append(header)
        self.total_size += header.get_size()

    def remove_header(self, header):
        if header in self.stack:
            self.stack.remove(header)
            self.total_size -= header.get_size()

    def get_size(self):
        return self.total_size

    def __repr__(self):
        return f"HopStack({self.stack})"


class VanillaINTPathHeader:
    """
    VanillaINT path header.
    For carrying flow_size.
    """

    def __init__(self):
        self.size = 0
        self.stack = {}

    def get_size(self):
        return self.size

    def get_field(self, key):
        """Get the value of a specific field in the path header."""
        return self.stack.get(key, None)

    def set_field(self, key, value):
        """
        Set the value of a specific field in the path header.
        Used for insert and update operations.
        """
        if key not in self.stack:
            self.size += 4  # Increase size if adding a new field
        self.stack[key] = value

    def remove_field(self, key):
        """Remove a specific field from the path header."""
        if key in self.stack:
            del self.stack[key]
            self.size -= 4  # Decrease size when removing a field

    def __repr__(self):
        return f"PathHeader({self.stack})"


if __name__ == "__main__":
    hop_header = VanillaINTPerHopHeader()
    hop_header.node = "s1"
    print(hop_header)

    hop_stack = VanillaINTPerHopStack()
    hop_stack.add_header(hop_header)
    print(hop_stack)

    hop_header = VanillaINTPerHopHeader()
    hop_header.node = "s2"
    hop_stack.add_header(hop_header)
    print(hop_stack)

    path_header = VanillaINTPathHeader()
    path_header.set_field("flow_size", 100)
    print(path_header)

    print(path_header.get_field("flow_size"))
