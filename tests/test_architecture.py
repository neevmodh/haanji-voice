"""The conversational layer must never reach the bank directly: only the Policy Gate may."""
import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "backend" / "haanji"


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
    return out


def test_dialogue_and_voice_never_import_the_bank():
    for folder in ("dialogue", "kb", "voice"):
        for f in (PKG / folder).rglob("*.py"):
            bad = {m for m in imports(f) if "bank_sim" in m}
            assert not bad, f"{f.relative_to(PKG)} imports {bad}"


def test_gate_has_no_language_model_dependency():
    for f in (PKG / "gate").rglob("*.py"):
        assert not {m for m in imports(f) if m.split(".")[0] in ("openai", "anthropic", "groq", "google")}, f


def test_no_function_hides_an_import_behind_a_local_name():
    """Such a function works until the one line that needs the import: then it raises, in the middle of a call."""
    for f in PKG.rglob("*.py"):
        tree = ast.parse(f.read_text())
        top = {(a.asname or a.name).split(".")[0] for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        for fn in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            hidden = top & {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            assert not hidden, f"{f.relative_to(PKG)}: {fn.name} hides {hidden}"
