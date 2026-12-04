"""Graph-Kern: Zyklenprüfung, topologische Reihenfolge, parallele Ebenen.

Genutzt vom schedule-Tool (Vorgänge) und vom LAB_PLANNER-Ablauf (Experimente).
`edges` sind Paare (vorher, nachher).
"""


class CycleError(ValueError):
  """The graph has a cycle; `nodes` lists one cycle in order."""

  def __init__(self, nodes):
    self.nodes = list(nodes)
    super().__init__("cycle: " + " -> ".join(map(str, self.nodes + self.nodes[:1])))


class UnknownNodeError(ValueError):
  pass


def _adjacency(nodes, edges):
  nodes = list(dict.fromkeys(nodes))
  known = set(nodes)
  succ = {n: [] for n in nodes}
  for a, b in edges:
    for x in (a, b):
      if x not in known:
        raise UnknownNodeError(f"edge {a}->{b}: unknown node {x!r}")
    succ[a].append(b)
  return nodes, succ


def find_cycle(nodes, edges):
  """One cycle as a list of nodes, or None."""
  nodes, succ = _adjacency(nodes, edges)
  color = dict.fromkeys(nodes, 0)  # 0 new, 1 on stack, 2 done
  for root in nodes:
    if color[root]:
      continue
    stack, path = [(root, iter(succ[root]))], [root]
    color[root] = 1
    while stack:
      node, it = stack[-1]
      nxt = next(it, None)
      if nxt is None:
        color[node] = 2
        stack.pop()
        path.pop()
      elif color[nxt] == 1:
        return path[path.index(nxt):]
      elif color[nxt] == 0:
        color[nxt] = 1
        stack.append((nxt, iter(succ[nxt])))
        path.append(nxt)
  return None


def topo_order(nodes, edges):
  """Nodes in dependency order (stable: input order among ready nodes)."""
  cycle = find_cycle(nodes, edges)
  if cycle:
    raise CycleError(cycle)
  return [n for level in levels(nodes, edges) for n in level]


def levels(nodes, edges):
  """Groups of nodes that can run in parallel, in order."""
  cycle = find_cycle(nodes, edges)
  if cycle:
    raise CycleError(cycle)
  nodes, succ = _adjacency(nodes, edges)
  indeg = dict.fromkeys(nodes, 0)
  for a in nodes:
    for b in succ[a]:
      indeg[b] += 1
  out, ready = [], [n for n in nodes if indeg[n] == 0]
  while ready:
    out.append(ready)
    nxt = []
    for a in ready:
      for b in succ[a]:
        indeg[b] -= 1
        if indeg[b] == 0:
          nxt.append(b)
    order = {n: i for i, n in enumerate(nodes)}
    ready = sorted(nxt, key=order.get)
  return out


def predecessors(nodes, edges):
  pred = {n: [] for n in nodes}
  for a, b in edges:
    pred[b].append(a)
  return pred
