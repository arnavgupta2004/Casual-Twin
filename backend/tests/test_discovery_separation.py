"""Architectural guarantees: discovery cannot see the ground truth.

Static check: no module in ``causaltwin/discovery`` imports the simulator,
the evaluation package, or mentions the ground-truth file.
Runtime check: importing the discovery package and running PCMCI+ in a
fresh interpreter loads no simulator/evaluation module.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

DISCOVERY_DIR = Path(__file__).resolve().parents[1] / "causaltwin" / "discovery"
FORBIDDEN_PREFIXES = ("causaltwin.simulator", "causaltwin.evaluation", "causaltwin.data", "app")
FORBIDDEN_STRINGS = ("ground_truth_dag", "ground_truth_edges", "MECHANISMS", "_latent")


def discovery_modules() -> list[Path]:
    files = sorted(DISCOVERY_DIR.glob("*.py"))
    assert len(files) >= 10
    return files


@pytest.mark.parametrize("path", discovery_modules(), ids=lambda p: p.name)
def test_discovery_module_imports_nothing_forbidden(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for name in names:
            assert not name.startswith(FORBIDDEN_PREFIXES), f"{path.name} imports {name}"


@pytest.mark.parametrize("path", discovery_modules(), ids=lambda p: p.name)
def test_discovery_module_does_not_reference_ground_truth(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    code_only = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
    tree = ast.parse(code_only)
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    docstrings = {ast.get_docstring(n) for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))}
    for s in strings:
        if s in docstrings:
            continue
        for bad in FORBIDDEN_STRINGS:
            assert bad not in s, f"{path.name} references {bad!r}"
    identifiers = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
                  {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not identifiers & {"MECHANISMS", "ground_truth_edges", "ground_truth_document", "induced_reference"}


def test_running_discovery_loads_no_simulator_or_evaluation_module() -> None:
    pytest.importorskip("tigramite")
    pytest.importorskip("causallearn")
    code = (
        "import sys, numpy as np\n"
        "from causaltwin.discovery import EpisodeData, PCMCIPlusConfig, PreprocessingConfig, discover\n"
        "rng = np.random.default_rng(0)\n"
        "arrs = tuple(rng.normal(size=(60, 3)).cumsum(axis=0) for _ in range(2))\n"
        "d = EpisodeData(arrs, ('e0', 'e1'), ('S', 'S'), ('x', 'y', 'z'), (0, 0))\n"
        "discover(d, 'pcmci-plus', PCMCIPlusConfig(), PreprocessingConfig(expected_steps=None))\n"
        "discover(EpisodeData(tuple(rng.normal(size=(5, 3)) for _ in range(30)), tuple(f'e{i}' for i in range(30)),"
        " ('S',) * 30, ('x', 'y', 'z'), (0,) * 30), 'pc', static=__import__('causaltwin.discovery', fromlist=['x'])"
        ".StaticBaselineConfig(transition_step=3))\n"
        "bad = [m for m in sys.modules if m.startswith(('causaltwin.simulator', 'causaltwin.evaluation', 'causaltwin.data'))]\n"
        "print(bad)\n"
        "assert not bad, bad\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_evaluation_is_imported_only_after_discovery_in_benchmark_cells() -> None:
    """In ``run_cell`` the reference graph is loaded after ``discover`` returns."""
    source = (Path(__file__).resolve().parents[1] / "causaltwin" / "evaluation" / "benchmark.py").read_text()
    body = source[source.index("def run_cell"):source.index("def run_cells")]
    assert body.index("discover(data") < body.index("ref = induced_reference()")
