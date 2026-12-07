"""
clustering/union_find.py — Union-Find (Disjoint Set Union) Data Structure
===========================================================================

Implements the Union-Find data structure for grouping dark web domains
into criminal organizations based on shared identifiers.

Why Union-Find?
    - Domains sharing an identifier likely belong to the same organization
    - Union-Find efficiently groups connected domains: O(α(n)) per operation
    - Path compression + union by rank = near-constant time
    - Perfect for incremental discovery: as new links are found, merge sets

How It Works in Our Pipeline:
    1. Each domain starts in its own set
    2. When two domains share an identifier → union(domain_a, domain_b)
    3. After processing all shared identifiers, each set = one organization
    4. The representative element (root) of each set = organization ID

Usage:
    from clustering.union_find import UnionFind
    uf = UnionFind()
    uf.union("market1.onion", "market2.onion")
    print(uf.find("market1.onion"))  # Same root as market2
    print(uf.get_clusters())         # Groups of connected domains
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import setup_logging

logger = setup_logging("union_find")


class UnionFind:
    """
    Union-Find with path compression and union by rank.

    Provides near-O(1) amortized time for union and find operations.
    Elements are added lazily on first reference.

    Attributes:
        parent: Dict mapping element → its parent
        rank: Dict mapping element → its tree rank (for balancing)
        size: Dict mapping root → size of its set
    """

    def __init__(self):
        """Initialize empty Union-Find structure."""
        self.parent: dict[str, str] = {}
        self.rank: dict[str, int] = {}
        self.size: dict[str, int] = {}

    def _make_set(self, x: str):
        """Create a new singleton set for element x."""
        if x not in self.parent:
            self.parent[x] = x
            self.rank[x] = 0
            self.size[x] = 1

    def find(self, x: str) -> str:
        """
        Find the representative (root) of x's set with path compression.

        Path compression: makes every node on the path point directly
        to the root, flattening the tree for future lookups.

        Args:
            x: Element to find the root of

        Returns:
            Root element of x's set
        """
        self._make_set(x)

        # Path compression (iterative to avoid stack overflow)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]

        # Compress path: point everything to root
        while self.parent[x] != root:
            next_x = self.parent[x]
            self.parent[x] = root
            x = next_x

        return root

    def union(self, x: str, y: str) -> bool:
        """
        Merge the sets containing x and y.

        Uses union by rank: attaches the shorter tree under the
        taller tree's root to keep trees balanced.

        Args:
            x: First element
            y: Second element

        Returns:
            True if sets were merged (False if already in same set)
        """
        self._make_set(x)
        self._make_set(y)

        root_x = self.find(x)
        root_y = self.find(y)

        # Already in the same set
        if root_x == root_y:
            return False

        # Union by rank
        if self.rank[root_x] < self.rank[root_y]:
            root_x, root_y = root_y, root_x  # Ensure root_x has higher rank

        self.parent[root_y] = root_x
        self.size[root_x] += self.size[root_y]

        if self.rank[root_x] == self.rank[root_y]:
            self.rank[root_x] += 1

        return True

    def connected(self, x: str, y: str) -> bool:
        """Check if x and y are in the same set."""
        return self.find(x) == self.find(y)

    def get_set_size(self, x: str) -> int:
        """Get the size of the set containing x."""
        root = self.find(x)
        return self.size[root]

    def get_clusters(self) -> list[set[str]]:
        """
        Get all clusters (sets) as a list of sets.

        Returns:
            List of sets, each containing the elements in one cluster
        """
        clusters: dict[str, set] = {}
        for element in self.parent:
            root = self.find(element)
            if root not in clusters:
                clusters[root] = set()
            clusters[root].add(element)

        return list(clusters.values())

    def get_clusters_sorted(self) -> list[set[str]]:
        """Get clusters sorted by size (largest first)."""
        clusters = self.get_clusters()
        return sorted(clusters, key=len, reverse=True)

    def num_clusters(self) -> int:
        """Count the number of distinct clusters."""
        roots = set()
        for element in self.parent:
            roots.add(self.find(element))
        return len(roots)

    def num_elements(self) -> int:
        """Count total number of elements."""
        return len(self.parent)

    def get_stats(self) -> dict:
        """Get Union-Find statistics."""
        clusters = self.get_clusters()
        sizes = [len(c) for c in clusters]
        return {
            "total_elements": self.num_elements(),
            "num_clusters": len(clusters),
            "largest_cluster": max(sizes) if sizes else 0,
            "avg_cluster_size": round(
                sum(sizes) / max(len(sizes), 1), 2
            ),
            "singleton_count": sum(1 for s in sizes if s == 1),
        }


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing UnionFind...")
    uf = UnionFind()

    # Simulate: domains sharing identifiers
    # market1 and market2 share an email
    uf.union("market1.onion", "market2.onion")
    # market2 and market3 share a BTC address
    uf.union("market2.onion", "market3.onion")
    # forum1 is separate
    uf.union("forum1.onion", "forum2.onion")

    print(f"  Clusters: {uf.num_clusters()}")
    print(f"  Connected m1-m3? {uf.connected('market1.onion', 'market3.onion')}")
    print(f"  Connected m1-f1? {uf.connected('market1.onion', 'forum1.onion')}")

    for i, cluster in enumerate(uf.get_clusters_sorted()):
        print(f"  Cluster {i + 1}: {cluster}")

    print(f"  Stats: {uf.get_stats()}")
    print("  UnionFind OK!")
