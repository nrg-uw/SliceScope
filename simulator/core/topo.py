import logging

import networkx as nx
import simpy
from matplotlib import pyplot as plt

import simulator.config as cfg
from .link import LinkHelper
from .node import Switch, Host
from .routing import RoutingStrategy, FirstHopRoutingStrategy

logger = logging.getLogger("intsim." + __name__)


class Topo:
    def __init__(self):
        self.G = nx.Graph()
        self.switches: dict[str, Switch] = {}
        self.hosts = {}
        self.collector = None
        self.src_hosts = []
        self.dst_hosts = []
        self.sink = []
        self.path_lengths = {}  # {(src, dst): length}

    def add_switch(self, switch):
        if not isinstance(switch, Switch):
            raise TypeError("switch must be of type Switch")
        self.G.add_node(switch.name, type="switch", data=switch)
        self.switches[switch.name] = switch
        switch.add_topology_graph(self.G)

    def add_host(self, host):
        if not isinstance(host, Host):
            raise TypeError("host must be of type Host")
        self.G.add_node(host.name, type="host", data=host)
        self.hosts[host.name] = host
        host.add_topology_graph(self.G)

    def add_link(self, node1, node2, port1, port2, weight, bandwidth=None):
        if not (self.G.has_node(node1) and self.G.has_node(node2)):
            raise ValueError("One or more nodes not in topology!")

        if node1.startswith("h") and node2.startswith("h"):
            raise ValueError("Cannot connect two hosts directly!")

        if (node1.startswith("s") and node2.startswith("h")) or (node1.startswith("h") and node2.startswith("s")):
            switch, host = (node1, node2) if node1.startswith("s") else (node2, node1)

            switch_obj = self.switches[switch]
            host_obj = self.hosts[host]
            switch_obj.connected_hosts.append(host_obj)
            host_obj.connected_switch = switch_obj

        self.G.add_edge(node1, node2, ports={node1: port1, node2: port2}, weight=weight, bandwidth=bandwidth)

    def add_src_host(self, host_name):
        if host_name not in self.hosts:
            raise ValueError("Host not in topology!")
        self.src_hosts.append(host_name)

    def add_dst_host(self, host_name):
        if host_name not in self.hosts:
            raise ValueError("Host not in topology!")
        self.dst_hosts.append(host_name)

    def add_sink(self, sink_name):
        if sink_name not in self.switches:
            raise ValueError("Switch not in topology!")
        self.sink.append(sink_name)

    def info(self):
        logger.info(f"Created {self.G} | Nodes: {list(self.G.nodes())} | Edges: {list(self.G.edges())}")

    def compute_next_hops(self):
        logger.debug("Computing next hops...")
        for node_name in self.G.nodes():
            node = self.G.nodes[node_name]["data"]
            node.compute_next_hop(self)
            logger.debug(f"Next hops for {node.name}: {node.next_hop}")

        for src, dst in zip(self.src_hosts, self.dst_hosts):
            self.path_lengths[(src, dst)] = nx.shortest_path_length(self.G, src, dst, weight="weight")

        logger.debug(f"Path lengths: {self.path_lengths}")

    def draw_topo(self, ports=False):
        plt.rcParams.update(
            {
                "axes.labelsize": 10,
                "font.size": 10,
                "legend.fontsize": 10,
                "xtick.labelsize": 10,
                "ytick.labelsize": 10,
                "text.usetex": True,
                "font.family": "serif",
                "figure.figsize": [4.5, 4.5],
                "legend.fancybox": False,
                "legend.frameon": True,
                "legend.edgecolor": "black",
            }
        )

        pos = nx.spring_layout(self.G, seed=50)
        fig, ax = plt.subplots()

        # Draw the graph with improved styling
        pos = nx.spring_layout(self.G, seed=6)  # 6, 51

        node_types = {"switch": [], "host": []}

        for node_name in self.G.nodes():
            if node_name in self.switches:
                node_types["switch"].append(node_name)
            elif node_name in self.hosts:
                node_types["host"].append(node_name)

        node_colors = {"switch": "lightblue", "host": "lightgreen"}
        node_shapes = {"switch": "s", "host": "o"}

        for node_type, nodes in node_types.items():
            nx.draw_networkx_nodes(
                self.G,
                pos,
                nodelist=nodes,
                node_color=node_colors[node_type],
                node_shape=node_shapes[node_type],
                edgecolors="black",
                label=node_type,
            )

        nx.draw_networkx_edges(self.G, pos, width=1.0, alpha=0.5)
        nx.draw_networkx_labels(self.G, pos, font_color="black")

        if ports:
            edge_labels = dict(((u, v), f"{d['ports'][u]}-{d['ports'][v]}") for u, v, d in self.G.edges(data=True))
            nx.draw_networkx_edge_labels(self.G, pos, edge_labels=edge_labels, font_color="black")

        # Add title and labels
        plt.title("Network Topology")
        legend = ax.legend(loc="best")
        # for legend_handle in legend.legend_handles:
        #     legend_handle.set_sizes([60])

        plt.tight_layout()
        plt.savefig(f"topo.pdf", format="pdf", dpi=300)
        logger.info("Topology saved to topo.pdf")
        plt.close()

    def draw_topo_5g(self, out_path="topo.pdf"):
        import matplotlib.pyplot as plt
        import networkx as nx

        pos = nx.kamada_kawai_layout(self.G)
        fig, ax = plt.subplots(figsize=(10, 6))

        # Node groups
        gnbs = [n for n in self.G.nodes if n.startswith("gnb")]
        upf = [n for n in self.G.nodes if n == "UPF"]
        switches = [n for n in self.G.nodes if n not in gnbs + upf]

        # Draw edges with proportional width
        for u, v, d in self.G.edges(data=True):
            bw = d.get("bandwidth", 1e9)
            width = bw / 1e10  # Normalize: 10G = 1.0
            nx.draw_networkx_edges(self.G, pos, edgelist=[(u, v)], width=width, edge_color="black", ax=ax)

        # Draw all nodes uniformly: white fill, black outline
        all_nodes = gnbs + switches + upf
        nx.draw_networkx_nodes(
            self.G, pos, nodelist=all_nodes, node_color="white", edgecolors="black", node_size=500, ax=ax
        )

        # Custom labels (shortened for gNBs)
        labels = {}
        for n in all_nodes:
            if n.startswith("gnb"):
                labels[n] = "g" + n[3:]  # gnb1 → g1
            else:
                labels[n] = n

        # Draw all labels in black with legible font size
        nx.draw_networkx_labels(self.G, pos, labels=labels, font_size=10, font_color="black", ax=ax)

        # Optional: Draw light gray edge bandwidth labels
        edge_labels = {(u, v): f"{d['bandwidth']/1e9:.0f}G" for u, v, d in self.G.edges(data=True)}
        nx.draw_networkx_edge_labels(self.G, pos, edge_labels=edge_labels, font_size=10, font_color="gray", ax=ax)

        ax.set_axis_off()
        fig.tight_layout()
        plt.savefig(out_path, dpi=300, bbox_inches="tight")
        plt.close()


class TopoHelper:
    """Builds an instance of Topo from the given parameters."""

    def __init__(
        self,
        env: simpy.Environment,
        link_helper: LinkHelper,
        switches: list,
        hosts: list,
        links: list,
        src_hosts: list,
        dst_hosts: list,
        routing_strategy=None,
    ):
        self.env = env
        self.link_helper: LinkHelper = link_helper
        self.switches = switches
        self.hosts = hosts
        self.links = links
        self.src_hosts = src_hosts
        self.dst_hosts = dst_hosts
        self.routing_strategy: RoutingStrategy = routing_strategy or FirstHopRoutingStrategy()
        self.topo = Topo()

    def build(self):
        """Builds the topology."""
        self.add_switches(self.switches)
        self.add_hosts(self.hosts)
        self.add_links(self.links)
        self.add_endpoints(self.src_hosts, self.dst_hosts)
        self.topo.info()
        self.topo.compute_next_hops()  # now that topo is built, compute next hops
        return self.topo

    def add_switches(self, switches):
        """Adds switches to the topology."""
        for switch in switches:
            self.topo.add_switch(Switch(switch, self.env, routing_strategy=self.routing_strategy))

    def add_hosts(self, hosts):
        """Adds hosts to the topology."""
        for host in hosts:
            self.add_host(host)

    def add_host(self, host: str):
        """Adds a host to the topology."""
        self.topo.add_host(Host(host, self.env))

        # if host is added afterwards, add it to the list
        if host not in self.hosts:
            self.hosts.append(host)

    def get_node(self, node_name):
        if node_name in self.switches:
            return self.topo.switches[node_name]
        elif node_name in self.hosts:
            return self.topo.hosts[node_name]
        else:
            raise ValueError("Node not in topology!")

    def add_links(self, links):
        """Adds links to the topology using the link helper."""
        for link in links:
            self.add_link(link)

    def add_link(self, link):
        """
        Adds a link to the topology using the link helper.
        Args:
            link (tuple): a tuple of (node1, node2) or (node1, node2, link_params)
            link_params (dict): a dictionary of link parameters (delay, loss, bandwidth)
        """
        if len(link) == 2:
            node1, node2 = link
            link_params = {}
        elif len(link) == 3:
            node1, node2, link_params = link
        else:
            raise ValueError("Link must be a tuple of (node1, node2) or (node1, node2, link_params)")

        delay = link_params.get("delay", None)
        loss = link_params.get("loss", None)
        bandwidth = link_params.get("bandwidth", None)

        node1_obj = self.get_node(node1)
        node2_obj = self.get_node(node2)

        links_obj = self.link_helper.install(node1_obj, node2_obj, delay=delay, loss=loss, bandwidth=bandwidth)
        port1_obj = links_obj[0].port1
        port2_obj = links_obj[0].port2

        port1 = port1_obj.name
        port2 = port2_obj.name
        self.topo.add_link(node1, node2, port1, port2, weight=1, bandwidth=bandwidth)

    def add_endpoints(self, src_hosts, dst_hosts):
        """Sets traffic sources and sinks."""
        for src in src_hosts:
            self.topo.add_src_host(src)
        for dst in dst_hosts:
            self.topo.add_dst_host(dst)

    def update(
        self, hosts: list[str], links: list[tuple[str, str]], src_hosts: list[str] = [], dst_hosts: list[str] = []
    ):
        """Updates the topology with new hosts and links."""
        self.add_hosts(hosts)
        self.add_links(links)
        self.add_endpoints(src_hosts, dst_hosts)
        self.topo.info()
        self.topo.compute_next_hops()
