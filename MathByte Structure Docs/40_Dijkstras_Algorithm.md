# Dijkstra's Algorithm (Shortest Path)

## 1. Mathematical Formula
Dijkstra's algorithm finds the shortest paths between nodes in a graph. For a given source node, it calculates the shortest path to all other nodes. The core relaxation step for updating the distance to a node $v$ via node $u$ is:
$$d(v) = \min(d(v), d(u) + w(u, v))$$

Where the algorithm iteratively selects the unvisited node $u$ with the minimum distance $d(u)$.

## 2. Notation
*   $u, v$: Vertices (nodes) in the graph.
*   $d(v)$: The current known shortest distance from the source to node $v$.
*   $w(u, v)$: The weight (cost) of the edge connecting $u$ to $v$.
*   $\min$: The minimum function.

## 3. Python Syntax Expression
```python
import heapq

def dijkstra(graph: dict, start: str) -> dict:
    \"\"\"
    Computes shortest paths from a start node using a priority queue.
    Graph format: {'A': {'B': 1, 'C': 4}, ...}
    \"\"\"
    distances = {node: float('infinity') for node in graph}
    distances[start] = 0
    pq = [(0, start)]

    while pq:
        current_distance, current_node = heapq.heappop(pq)

        # Optimization: skip if we found a better path already
        if current_distance > distances[current_node]:
            continue

        for neighbor, weight in graph[current_node].items():
            # Core relaxation formula: d(u) + w(u,v)
            distance = current_distance + weight

            # min(d(v), new_distance)
            if distance < distances[neighbor]:
                distances[neighbor] = distance
                heapq.heappush(pq, (distance, neighbor))

    return distances
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the relaxation step)*
```wat
(func $relax_edge (param $v_idx i32) (param $current_dist f64) (param $weight f64)
                  (param $distances_ptr i32)
  ;; Get current d(v)
  local.get $distances_ptr
  local.get $v_idx
  i32.const 8
  i32.mul
  i32.add
  f64.load
  local.tee $d_v

  ;; Calculate d(u) + w(u,v)
  local.get $current_dist
  local.get $weight
  f64.add
  local.tee $new_dist

  ;; Compare and update if new_dist < d_v
  f64.lt
  (if
    (then
      ;; Store new_dist
      ...
    )
  )
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `ad · lo` (17 bits)

**Explanation**:
Graph traversal is a fundamental requirement for the topological mapping in `manifold_generator.py`. The relaxation step executes in exactly two instructions: `ad` (Add the edge weight to the current distance) and `lo` (Logical OR / MAX / MIN bound operator). The `lo` codon acts as the hardware-level minimum selector, seamlessly performing max-plus/min-plus algebra to find optimal paths through the Codonic Address Space without standard branching latency.
