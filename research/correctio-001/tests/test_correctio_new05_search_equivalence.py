"""CORRECTIO NEW-05: an optimized search path must match alpha.2 workspace_search exactly."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs"))
import new05_search_equivalence_lab as lab  # noqa: E402


def _diffs(candidate):
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, data in lab.CORPUS.items():
            (root / name).write_bytes(data)
        for pat in lab.PATTERNS:
            for ic in (False, True):
                p = {"pattern": pat, "ignore_case": ic}
                if candidate(root, p) != lab.reference(root, p):
                    out.append((pat, ic))
    return out


def test_safe_prefilter_is_equivalent_on_hostile_corpus():
    assert _diffs(lab.c5_safe_prefilter) == []


def test_harness_detects_known_non_equivalent_fast_paths():
    assert _diffs(lab.c2_lower_contains)
    assert _diffs(lab.c4_newline_split)
