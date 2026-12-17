"""P-U47: a mensagem de checkpoint inválido diz quais campos estão errados e quais existem, e o SKILL.md
descreve o JSON do checkpoint. Rodar com PYTHONPATH=<arvore>/src e U47_TREE=<arvore>."""
import os
from pathlib import Path
import pytest
from ai_coordinator.storage import Store

FIELDS = ["changed_files", "checks", "decisions", "next_step", "pending", "summary"]

@pytest.fixture
def task(tmp_path):
    proj = tmp_path / "p"; proj.mkdir()
    st = Store(root=tmp_path / "root")
    t = st.new(str(proj), "objetivo de teste")
    return st, t

def test_unknown_field_message_names_field_and_allowed(task):
    st, t = task
    with pytest.raises(ValueError) as e:
        st.checkpoint(t["id"], t["revision"], {"progress": "x", "summary": "ok"})
    msg = str(e.value)
    assert "progress" in msg and all(f in msg for f in FIELDS)
    assert "summary," not in msg.split("aceitos")[0]  # known field not reported as unknown

def test_non_object_message_lists_fields(task):
    st, t = task
    with pytest.raises(ValueError) as e:
        st.checkpoint(t["id"], t["revision"], ["summary"])
    assert all(f in str(e.value) for f in FIELDS)

def test_valid_checkpoint_unchanged(task):
    st, t = task
    out = st.checkpoint(t["id"], t["revision"], {"summary": "feito", "pending": ["a"]})
    assert out["revision"] == t["revision"] + 1 and out["snapshot"]["summary"] == "feito"

@pytest.mark.parametrize("rel", ["skills/ai-coordinator/SKILL.md", "plugins/claude-code/skills/ai-coordinator/SKILL.md",
                                 "plugins/opencode/skills/ai-coordinator/SKILL.md"])
def test_skill_documents_checkpoint_fields(rel):
    tree = os.environ.get("U47_TREE")
    if not tree:
        pytest.skip("U47_TREE não definido")
    text = (Path(tree) / rel).read_text(encoding="utf-8")
    assert all(f in text for f in FIELDS)
