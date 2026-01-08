class SlicescopeShimHeader:
    """
    Simplified Shim Header.
    Only includes the bitmap for fair comparison with per-hop INT which does not include bitmap.
    """
    def __init__(self):
        self.size = 0.5  # for representing bitmap, 4 bits are needed for 1 intermediate and 3 telemetry metrics

    def __repr__(self):
        return f"ShimHeader(size={self.size})"

    def get_size(self):
        return self.size


class SlicescopeHopHeader:
    def __init__(self):
        self.size = 1.625  # bytes
        self.node = ""  # 10 bits
        self.high_delay = 0  # 1 bit
        self.high_loss = 0  # 1 bit
        self.high_jitter = 0  # 1 bit

    def get_size(self):
        return self.size

    def __repr__(self):
        components = [f"node={self.node}"]
        if self.high_delay:
            components.append(f"hd={self.high_delay}")
        if self.high_loss:
            components.append(f"hl={self.high_loss}")
        if self.high_jitter:
            components.append(f"hj={self.high_jitter}")
        return f"HopHeader({', '.join(components)})"


class SlicescopeHopStack:
    def __init__(self):
        self.stack: list[SlicescopeHopHeader] = []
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


class SlicescopePathHeader:
    """
    Path header for Slicescope.
    Stack can contain flow_size, latency, loss, jitter.
    """

    def __init__(self):
        self.stack: dict = {}
        self.size = 0  # Start with a total size of 0

    def get_size(self):
        return self.size

    # def update_size(self):
    #     self.size = len(self.stack) * 4  # 4 bytes per entry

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

    def update_stack(self, stack):
        self.stack = stack
        self.size = len(stack) * 4

    def __repr__(self):
        return f"PathHeader({self.stack})"


if __name__ == "__main__":
    hop_header = SlicescopeHopHeader()
    hop_header.node = "s1"
    hop_header.high_delay = 1
    print(hop_header)

    path_header = SlicescopePathHeader()
    print(path_header)
    print(f"Size of path header: {path_header.get_size()} bytes")

    path_header.set_field("flow_size", 100)
    path_header.set_field("latency", 10)
    print(path_header)
    print(f"Size of path header: {path_header.get_size()} bytes")
    print(f"Path latency: {path_header.get_field('latency')}")

    per_hop_stack = SlicescopeHopStack()
    per_hop_stack.stack.append(hop_header)
    hop_header = SlicescopeHopHeader()
    hop_header.node = "s2"
    per_hop_stack.stack.append(hop_header)
    print(per_hop_stack)

    path_header.set_field("jitter", 5)
    print(path_header)
    print(f"Size of path header: {path_header.get_size()} bytes")

    path_header.remove_field("latency")
    print(path_header)
    print(f"Size of path header: {path_header.get_size()} bytes")
