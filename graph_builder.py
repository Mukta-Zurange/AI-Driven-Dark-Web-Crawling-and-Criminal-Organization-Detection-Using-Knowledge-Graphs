"""
knowledge_graph/graph_builder.py — Knowledge Graph Construction
=================================================================

Builds a Knowledge Graph from crawled dark web data using NetworkX.

The graph models relationships between dark web entities:
    - Nodes: .onion domains, identifiers (emails, BTC addresses, etc.)
    - Edges: "found_on" links between identifiers and domains
    - Shared identifiers create cross-domain edges that reveal organizations

Graph Metrics Computed:
    - Degree centrality: How connected a node is
    - Betweenness centrality: How much a node bridges different parts
    - PageRank: Importance based on link structure
    - Community detection: Connected component analysis

Why Knowledge Graphs?
    - Criminal organizations reuse identifiers across domains
    - A BTC address on 5 different drug markets → same operator
    - Graph analysis reveals organizational structure invisible
      in raw page-by-page analysis
    - Centrality metrics identify the most important actors

Usage:
    from knowledge_graph.graph_builder import KnowledgeGraphBuilder
    builder = KnowledgeGraphBuilder()
    builder.build_from_identifiers(identifiers)
    stats = builder.compute_metrics()
"""

import sys
import os
import json
from collections import defaultdict
from datetime import datetime, timezone

import networkx as nx

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import setup_logging
from database.mongo_handler import MongoHandler

logger = setup_logging("graph_builder")


class KnowledgeGraphBuilder:
    """
    Builds and analyzes a knowledge graph of dark web entities.

    The graph structure:
        - Domain nodes (type="domain"): .onion addresses
        - Identifier nodes (type="identifier"): emails, BTC, etc.
        - Edges: connect identifiers to their source domains
        - Cross-domain edges: same identifier on multiple domains

    Attributes:
        graph: NetworkX Graph instance
        db: MongoHandler for persistence
        metrics: Computed graph metrics
    """

    def __init__(self, db: MongoHandler = None):
        """
        Initialize the knowledge graph builder.

        Args:
            db: MongoHandler instance (creates one if not provided)
        """
        self.graph = nx.Graph()
        self.db = db or MongoHandler()
        self.metrics: dict = {}

    def add_domain_node(self, domain: str, metadata: dict = None):
        """
        Add a domain node to the graph.

        Args:
            domain: .onion domain string
            metadata: Optional dict of domain attributes
        """
        self.graph.add_node(
            domain,
            node_type="domain",
            label=domain,
            **(metadata or {}),
        )

    def add_identifier_node(self, identifier_type: str,
                             identifier_value: str,
                             metadata: dict = None):
        """
        Add an identifier node to the graph.

        The node ID is "{type}:{value}" to avoid collisions between
        different identifier types with the same string value.

        Args:
            identifier_type: Type (email, bitcoin, etc.)
            identifier_value: The actual identifier string
            metadata: Optional attributes
        """
        node_id = f"{identifier_type}:{identifier_value}"
        self.graph.add_node(
            node_id,
            node_type="identifier",
            identifier_type=identifier_type,
            value=identifier_value,
            label=identifier_value[:30],
            **(metadata or {}),
        )

    def add_edge(self, source: str, target: str,
                  edge_type: str = "found_on",
                  metadata: dict = None):
        """
        Add an edge between two nodes.

        Args:
            source: Source node ID
            target: Target node ID
            edge_type: Relationship type (default "found_on")
            metadata: Optional edge attributes
        """
        self.graph.add_edge(
            source, target,
            edge_type=edge_type,
            **(metadata or {}),
        )

    def build_from_identifiers(self, identifiers: list[dict]):
        """
        Build the graph from a list of extracted identifiers.

        Each identifier dict has:
            - type: identifier type
            - value: identifier string
            - source_domain: .onion domain it was found on
            - source_url: specific URL

        This creates:
            1. A domain node for each unique domain
            2. An identifier node for each unique identifier
            3. An edge from each identifier to its source domain

        Args:
            identifiers: List of identifier dicts from IdentifierExtractor
        """
        logger.info(f"Building graph from {len(identifiers)} identifiers...")

        # Track unique domains and identifiers
        domains_seen = set()
        identifiers_seen = set()

        for ident in identifiers:
            id_type = ident.get("type", "unknown")
            id_value = ident.get("value", "")
            domain = ident.get("source_domain", "")

            if not id_value or not domain:
                continue

            # Add domain node
            if domain not in domains_seen:
                self.add_domain_node(domain)
                domains_seen.add(domain)

            # Add identifier node
            node_id = f"{id_type}:{id_value}"
            if node_id not in identifiers_seen:
                self.add_identifier_node(id_type, id_value)
                identifiers_seen.add(node_id)

            # Add edge: identifier → domain
            self.add_edge(
                node_id, domain,
                edge_type="found_on",
                metadata={"source_url": ident.get("source_url", "")},
            )

        # Store edges in database
        edges_for_db = []
        for u, v, data in self.graph.edges(data=True):
            edges_for_db.append({
                "source": u,
                "target": v,
                "edge_type": data.get("edge_type", "found_on"),
                "source_url": data.get("source_url", ""),
            })

        if edges_for_db:
            self.db.store_edges_bulk(edges_for_db)

        logger.info(
            f"Graph built: {self.graph.number_of_nodes()} nodes, "
            f"{self.graph.number_of_edges()} edges"
        )
        logger.info(
            f"  Domains: {len(domains_seen)}, "
            f"Identifiers: {len(identifiers_seen)}"
        )

    def compute_metrics(self) -> dict:
        """
        Compute graph centrality and structural metrics.

        Metrics computed:
            - Degree centrality: normalized degree per node
            - Betweenness centrality: bridge importance
            - PageRank: link-based importance
            - Connected components: isolated subgraphs
            - Density: how complete the graph is

        Returns:
            Dict of computed metrics
        """
        if self.graph.number_of_nodes() == 0:
            logger.warning("Graph is empty — no metrics to compute")
            return {}

        logger.info("Computing graph metrics...")

        # Degree centrality
        degree_centrality = nx.degree_centrality(self.graph)

        # Betweenness centrality
        betweenness = nx.betweenness_centrality(self.graph)

        # PageRank
        try:
            pagerank = nx.pagerank(self.graph)
        except nx.PowerIterationFailedConvergence:
            logger.warning("PageRank didn't converge, using degree centrality")
            pagerank = degree_centrality

        # Connected components
        components = list(nx.connected_components(self.graph))
        component_sizes = sorted(
            [len(c) for c in components], reverse=True
        )

        # Graph-level metrics
        self.metrics = {
            "num_nodes": self.graph.number_of_nodes(),
            "num_edges": self.graph.number_of_edges(),
            "density": round(nx.density(self.graph), 6),
            "num_components": len(components),
            "largest_component_size": component_sizes[0] if component_sizes else 0,
            "component_sizes": component_sizes[:20],  # Top 20
            "avg_degree": round(
                sum(dict(self.graph.degree()).values()) /
                max(self.graph.number_of_nodes(), 1), 2
            ),
        }

        # Node-level metrics — stored on nodes
        for node in self.graph.nodes():
            self.graph.nodes[node]["degree_centrality"] = round(
                degree_centrality.get(node, 0), 6
            )
            self.graph.nodes[node]["betweenness_centrality"] = round(
                betweenness.get(node, 0), 6
            )
            self.graph.nodes[node]["pagerank"] = round(
                pagerank.get(node, 0), 6
            )

        # Top nodes by each metric
        self.metrics["top_degree"] = self._top_nodes(degree_centrality, 10)
        self.metrics["top_betweenness"] = self._top_nodes(betweenness, 10)
        self.metrics["top_pagerank"] = self._top_nodes(pagerank, 10)

        logger.info(f"Metrics computed:")
        logger.info(f"  Nodes: {self.metrics['num_nodes']}")
        logger.info(f"  Edges: {self.metrics['num_edges']}")
        logger.info(f"  Components: {self.metrics['num_components']}")
        logger.info(f"  Density: {self.metrics['density']}")

        return self.metrics

    def _top_nodes(self, metric_dict: dict, n: int = 10) -> list[dict]:
        """Get top-N nodes by a metric."""
        sorted_nodes = sorted(
            metric_dict.items(), key=lambda x: x[1], reverse=True
        )[:n]
        return [
            {
                "node": node,
                "score": round(score, 6),
                "type": self.graph.nodes[node].get("node_type", "unknown"),
            }
            for node, score in sorted_nodes
        ]

    def get_cross_domain_identifiers(self) -> list[dict]:
        """
        Find identifiers that connect multiple domains.

        These are the KEY indicators of criminal organizations —
        an identifier node connected to 2+ domain nodes means the
        same actor operates on multiple dark web sites.

        Returns:
            List of dicts with identifier info and connected domains
        """
        cross_domain = []

        for node in self.graph.nodes():
            node_data = self.graph.nodes[node]
            if node_data.get("node_type") != "identifier":
                continue

            # Get neighbor domains
            neighbors = list(self.graph.neighbors(node))
            connected_domains = [
                n for n in neighbors
                if self.graph.nodes[n].get("node_type") == "domain"
            ]

            if len(connected_domains) >= 2:
                cross_domain.append({
                    "identifier": node,
                    "type": node_data.get("identifier_type", "unknown"),
                    "value": node_data.get("value", ""),
                    "domains": connected_domains,
                    "num_domains": len(connected_domains),
                    "degree_centrality": node_data.get(
                        "degree_centrality", 0
                    ),
                })

        # Sort by number of connected domains
        cross_domain.sort(key=lambda x: x["num_domains"], reverse=True)

        logger.info(
            f"Found {len(cross_domain)} cross-domain identifiers"
        )
        return cross_domain

    def get_domain_connections(self) -> list[dict]:
        """
        Find pairs of domains connected by shared identifiers.

        Returns:
            List of domain-pair connections with linking identifiers
        """
        domain_links = defaultdict(list)

        for node in self.graph.nodes():
            node_data = self.graph.nodes[node]
            if node_data.get("node_type") != "identifier":
                continue

            neighbors = list(self.graph.neighbors(node))
            domains = [
                n for n in neighbors
                if self.graph.nodes[n].get("node_type") == "domain"
            ]

            # Create pairs of connected domains
            for i in range(len(domains)):
                for j in range(i + 1, len(domains)):
                    pair = tuple(sorted([domains[i], domains[j]]))
                    domain_links[pair].append({
                        "identifier": node,
                        "type": node_data.get("identifier_type", "unknown"),
                        "value": node_data.get("value", ""),
                    })

        # Convert to list
        connections = [
            {
                "domain_a": pair[0],
                "domain_b": pair[1],
                "shared_identifiers": identifiers,
                "strength": len(identifiers),
            }
            for pair, identifiers in sorted(
                domain_links.items(), key=lambda x: -len(x[1])
            )
        ]

        logger.info(f"Found {len(connections)} domain-to-domain connections")
        return connections

    def export_for_visualization(self) -> dict:
        """
        Export the graph in a format suitable for visualization.

        Returns:
            Dict with 'nodes' and 'edges' lists for D3.js / Streamlit
        """
        nodes = []
        for node, data in self.graph.nodes(data=True):
            nodes.append({
                "id": node,
                "label": data.get("label", node[:20]),
                "type": data.get("node_type", "unknown"),
                "identifier_type": data.get("identifier_type", ""),
                "degree_centrality": data.get("degree_centrality", 0),
                "betweenness_centrality": data.get("betweenness_centrality", 0),
                "pagerank": data.get("pagerank", 0),
            })

        edges = []
        for u, v, data in self.graph.edges(data=True):
            edges.append({
                "source": u,
                "target": v,
                "type": data.get("edge_type", "found_on"),
            })

        return {"nodes": nodes, "edges": edges}

    def export_gexf(self, filepath: str):
        """Export graph in GEXF format (for Gephi visualization)."""
        nx.write_gexf(self.graph, filepath)
        logger.info(f"Graph exported to {filepath}")

    def export_graphml(self, filepath: str):
        """Export graph in GraphML format."""
        nx.write_graphml(self.graph, filepath)
        logger.info(f"Graph exported to {filepath}")

    def get_stats(self) -> dict:
        """Get current graph statistics."""
        node_types = defaultdict(int)
        for _, data in self.graph.nodes(data=True):
            node_types[data.get("node_type", "unknown")] += 1

        return {
            "num_nodes": self.graph.number_of_nodes(),
            "num_edges": self.graph.number_of_edges(),
            "node_types": dict(node_types),
            "metrics_computed": bool(self.metrics),
        }


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing KnowledgeGraphBuilder...")
    builder = KnowledgeGraphBuilder()

    # Simulate identifiers from two domains sharing an email
    test_identifiers = [
        {"type": "email", "value": "vendor@proton.me",
         "source_domain": "market1.onion", "source_url": "http://market1.onion/"},
        {"type": "bitcoin", "value": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
         "source_domain": "market1.onion", "source_url": "http://market1.onion/"},
        {"type": "email", "value": "vendor@proton.me",
         "source_domain": "market2.onion", "source_url": "http://market2.onion/"},
        {"type": "telegram", "value": "@darkvendor",
         "source_domain": "market2.onion", "source_url": "http://market2.onion/"},
        {"type": "bitcoin", "value": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
         "source_domain": "market3.onion", "source_url": "http://market3.onion/"},
    ]

    builder.build_from_identifiers(test_identifiers)
    print(f"  Graph: {builder.get_stats()}")

    metrics = builder.compute_metrics()
    print(f"  Components: {metrics.get('num_components')}")
    print(f"  Density: {metrics.get('density')}")

    cross_domain = builder.get_cross_domain_identifiers()
    print(f"  Cross-domain identifiers: {len(cross_domain)}")
    for cd in cross_domain:
        print(f"    {cd['type']}:{cd['value'][:30]} → {cd['domains']}")

    connections = builder.get_domain_connections()
    print(f"  Domain connections: {len(connections)}")

    print("  KnowledgeGraphBuilder OK!")
