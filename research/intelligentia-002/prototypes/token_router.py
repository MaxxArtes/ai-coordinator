"""INTELLIGENTIA 002 - prototype: fast path for small tasks.

Deterministic router that runs BEFORE any model call:
  1. DETERMINISTIC: every requested fact is in verified memory with the current source sha
     -> answer without inference (0 model requests).
  2. ONE_SHOT: few unresolved facts, all resolvable through the symbol map
     -> the coordinator prefetches the exact line ranges and sends ONE request with a minimal
        prefix and a SELECTIVE symbol-map slice (no ToolSearch, no denied tool, no discovery turn).
  3. BATCHED: otherwise, one batched retrieval turn + answer (2 requests), selective map.
A miss (evidence not covered) triggers an INCREMENTAL retry that fetches only the missing ranges.
Identical or overlapping ranges inside a task are merged (no redundant reads).
"""


def merge_ranges(ranges):
    """Merge overlapping/adjacent (file, a, z) ranges; returns sorted list."""
    out = []
    for r, a, z in sorted(ranges):
        if out and out[-1][0] == r and a <= out[-1][2] + 1:
            out[-1] = (r, out[-1][1], max(out[-1][2], z))
        else:
            out.append((r, a, z))
    return out


def full_map_bytes(corpus):
    return sum(len(f"{n} {r}:{a}-{z}\n") for n, locs in corpus.defs.items() for r, a, z in locs)


def selective_map_bytes(corpus, names):
    return sum(len(f"{n} {r}:{a}-{z}\n") for n in names for r, a, z in corpus.defs.get(n, []))


def route(n_unresolved, all_in_map, one_shot_max=2):
    if n_unresolved == 0:
        return "DETERMINISTIC"
    if n_unresolved <= one_shot_max and all_in_map:
        return "ONE_SHOT"
    return "BATCHED"
