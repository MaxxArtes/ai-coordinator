"""Cópia mínima de merge_ranges (INTELLIGENTIA 002 token_router) para o harness rodar sem o protótipo."""


def merge_ranges(ranges):
    out = []
    for r, a, z in sorted(ranges):
        if out and out[-1][0] == r and a <= out[-1][2] + 1:
            out[-1] = (r, out[-1][1], max(out[-1][2], z))
        else:
            out.append((r, a, z))
    return out
