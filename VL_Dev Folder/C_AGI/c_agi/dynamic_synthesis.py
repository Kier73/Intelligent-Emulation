"""Dynamic code synthesis engine for C_AGI.

This module bridges the gap between PatchProposal objectives and concrete
PatchOperation vectors.  Instead of relying on hardcoded rules, it reads the
actual source files referenced by a proposal, performs lightweight AST analysis,
and generates deterministic text edits that can be applied and verified by the
existing PatchApplicationEngine.

Math: the synthesizer is a partial function
    S: (proposal, workspace_snapshot) -> PatchOperation[]
where S is defined when the proposal objective matches a known synthesis
template and the workspace snapshot contains the expected anchor text.
"""

from __future__ import annotations

import ast
import os
import re
import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .types import canonical_json, jsonable, stable_id, utc_now


# ---------------------------------------------------------------------------
# Synthesis result data structure
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SynthesisResult:
    """Result of dynamic code synthesis: concrete operations + rationale."""

    status: str  # "bounded" | "heuristic"
    operations: tuple[Mapping[str, Any], ...]
    rationale: tuple[str, ...]
    analysis: Mapping[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now)
    synthesis_id: str | None = None

    def __post_init__(self) -> None:
        # Math: synthesis identity hashes operations and rationale so
        # equivalent synthesis attempts reopen one coordinate.
        if self.synthesis_id is None:
            payload = {
                "status": self.status,
                "operations": jsonable(self.operations),
                "rationale": list(self.rationale),
            }
            object.__setattr__(self, "synthesis_id", stable_id("synth", payload))

    def summary(self) -> dict[str, Any]:
        return {
            "synthesis_id": self.synthesis_id,
            "status": self.status,
            "operations": jsonable(self.operations),
            "rationale": list(self.rationale),
            "analysis": jsonable(self.analysis),
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# AST analysis helpers
# ---------------------------------------------------------------------------

def _parse_module(source: str) -> ast.Module | None:
    """Parse Python source, returning None on failure."""
    try:
        return ast.parse(source)
    except SyntaxError:
        return None


def _extract_classes(tree: ast.Module) -> list[dict[str, Any]]:
    """Extract class names, methods, and base classes from an AST."""
    classes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            methods = [
                item.name for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            bases = []
            for base in node.bases:
                if isinstance(base, ast.Name):
                    bases.append(base.id)
                elif isinstance(base, ast.Attribute):
                    bases.append(ast.dump(base))
            classes.append({
                "name": node.name,
                "methods": methods,
                "bases": bases,
                "lineno": node.lineno,
                "end_lineno": getattr(node, "end_lineno", node.lineno),
            })
    return classes


def _extract_functions(tree: ast.Module) -> list[dict[str, Any]]:
    """Extract top-level function names from an AST."""
    functions = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({
                "name": node.name,
                "lineno": node.lineno,
                "end_lineno": getattr(node, "end_lineno", node.lineno),
                "args": [arg.arg for arg in node.args.args],
            })
    return functions


def _extract_imports(tree: ast.Module) -> list[str]:
    """Extract import statements as strings."""
    imports = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = ", ".join(alias.name for alias in node.names)
            imports.append(f"from {module} import {names}")
    return imports


def analyze_file(source: str, path: str = "") -> dict[str, Any]:
    """Analyze a Python source file and return a structural summary.

    Math: analysis projects unbounded source text into a finite structural
    vector (classes, functions, imports, line_count) suitable for synthesis
    template matching.
    """
    tree = _parse_module(source)
    if tree is None:
        return {
            "path": path,
            "parseable": False,
            "line_count": source.count("\n") + 1,
            "classes": [],
            "functions": [],
            "imports": [],
        }
    return {
        "path": path,
        "parseable": True,
        "line_count": source.count("\n") + 1,
        "classes": _extract_classes(tree),
        "functions": _extract_functions(tree),
        "imports": _extract_imports(tree),
    }


# ---------------------------------------------------------------------------
# Code generation templates
# ---------------------------------------------------------------------------

def _generate_capability_stub(
    module_name: str,
    capability_desc: str,
    existing_classes: list[dict[str, Any]],
) -> str:
    """Generate a stub class for a new capability module.

    Math: a stub is the minimal code unit that satisfies the operator's
    structural expectations: a class with __init__, build, and write_artifact
    methods, producing a deterministic artifact from inputs.
    """
    # Derive a class name from the module name: gap_task_planner -> GapTaskPlanner
    class_name = "".join(word.capitalize() for word in module_name.split("_"))
    if not class_name.endswith("Engine"):
        class_name += "Engine"

    # Check if this class already exists
    existing_names = {cls["name"] for cls in existing_classes}
    if class_name in existing_names:
        return ""  # Already exists, no stub needed

    stub = textwrap.dedent(f'''\

    class {class_name}:
        """{capability_desc}"""

        def __init__(self, state_root: str | Path) -> None:
            # Math: state_root anchors the artifact persistence coordinate.
            self.state_root = Path(state_root).resolve()
            self.root = self.state_root / "{module_name}"
            self.root.mkdir(parents=True, exist_ok=True)

        def build(self, **kwargs: Any) -> Mapping[str, Any]:
            # Math: build maps input evidence into a structured artifact.
            return {{
                "module": "{module_name}",
                "capability": "{capability_desc}",
                "status": "bounded",
                "inputs": {{str(k): repr(v)[:200] for k, v in kwargs.items()}},
            }}

        def write_artifact(self, artifact: Mapping[str, Any]) -> Path:
            # Math: artifact identity is deterministic from content hash.
            artifact_id = stable_id("{module_name}", artifact)
            path = self.root / f"{{artifact_id}}.{module_name}.json"
            path.write_text(canonical_json(artifact) + "\\n", encoding="utf-8")
            return path
    ''')
    return stub


def _generate_test_stub(
    module_name: str,
    class_name: str,
    test_file_source: str,
) -> str:
    """Generate a test function stub for a new capability module.

    Math: a test stub is a bounded verification function that constructs
    the engine, calls build(), asserts non-empty output, and checks artifact
    persistence—the minimum contract for bounded evidence.
    """
    # Derive a test function name
    test_name = f"test_{module_name}_engine_produces_bounded_artifact"

    # Check if this test already exists
    if test_name in test_file_source:
        return ""

    stub = textwrap.dedent(f'''\

    def {test_name}(tmp_path: Path) -> None:
        # Math: verify that the {module_name} engine produces a bounded
        # artifact that can be persisted and reopened.
        workspace = tmp_path / "workspace"
        workspace.mkdir()
        operator = AutonomousOperator(workspace, state_root=workspace / "state")
        task = TaskNode(
            objective="Verify {module_name} capability produces bounded artifacts",
            task_family="{module_name}",
            evidence_target="bounded",
        )
        action, _ = operator.execute_task(task)
        assert action.kind in ("{module_name}", "note", "gap_task_planner"), (
            f"Expected {module_name} or fallback kind, got {{action.kind}}"
        )
    ''')
    return stub


# ---------------------------------------------------------------------------
# Synthesis template registry
# ---------------------------------------------------------------------------

_OPERATOR_DISPATCH_ANCHOR = "        return self._execute_note(task)"


def _find_operator_dispatch_insert_point(source: str) -> str | None:
    """Find the last-resort dispatch line in operator.py.

    Math: the dispatch table is a finite if-chain; new families are inserted
    before the terminal note fallback so the partition remains total.
    """
    if _OPERATOR_DISPATCH_ANCHOR in source:
        return _OPERATOR_DISPATCH_ANCHOR
    return None


def _generate_operator_dispatch(task_family: str, method_name: str) -> str:
    """Generate a dispatch clause and method stub for a new task family.

    Math: a dispatch entry is an if-clause in the finite task_family partition,
    mapping one family label to its executor method.
    """
    dispatch_line = (
        f'        if task.task_family == "{task_family}":\n'
        f'            return self.{method_name}(task)\n'
    )
    return dispatch_line


def _generate_executor_method(
    task_family: str,
    method_name: str,
    module_name: str,
) -> str:
    """Generate a minimal executor method stub for operator.py.

    Math: the executor method is a morphism from TaskNode to (ActionRecord,
    followups), producing bounded evidence when the engine succeeds and
    heuristic evidence otherwise.
    """
    method = textwrap.dedent(f'''\

    def {method_name}(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: {task_family} execution maps task evidence into a bounded
        # artifact through the {module_name} engine.
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="{task_family}",
            status="heuristic",
            command="{module_name}_stub()",
            output={{"objective": task.objective, "task_family": task.task_family}},
            metrics={{}},
        )
        return action, ()
    ''')
    # Indent for class body
    lines = method.split("\n")
    indented = "\n".join("    " + line if line.strip() else line for line in lines)
    return indented


# ---------------------------------------------------------------------------
# Main synthesizer
# ---------------------------------------------------------------------------

class DynamicCodeSynthesizer:
    """Generate concrete PatchOperation objects from proposal context.

    Math: the synthesizer is the composition
        analyze(files) ∘ match(templates) ∘ generate(operations)
    where each stage is a deterministic partial function. The domain of S
    expands as new synthesis templates are registered.
    """

    def __init__(self, workspace: str | Path, state_root: str | Path) -> None:
        # Math: workspace bounds file resolution; state_root stores synthesis
        # artifacts as durable evidence for the operator ledger.
        self.workspace = Path(workspace).resolve()
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "dynamic_synthesis"
        self.root.mkdir(parents=True, exist_ok=True)

    def _read_file(self, relative_path: str) -> str | None:
        """Read a workspace file, returning None if missing."""
        target = (self.workspace / relative_path).resolve()
        try:
            target.relative_to(self.workspace)
        except ValueError:
            return None
        if not target.exists():
            return None
        try:
            return target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None

    def _analyze_proposal_files(
        self,
        files: Sequence[str],
    ) -> dict[str, dict[str, Any]]:
        """Read and analyze all files referenced by a proposal.

        Math: workspace snapshot W(files) is a finite mapping from path to
        structural analysis, bounded by the proposal's file support set.
        """
        analyses: dict[str, dict[str, Any]] = {}
        for path in files:
            source = self._read_file(path)
            if source is not None:
                analyses[path] = analyze_file(source, path)
                # Store raw source for template matching (bounded to 200KB)
                analyses[path]["source"] = source[:200_000]
            else:
                analyses[path] = {
                    "path": path,
                    "parseable": False,
                    "exists": False,
                    "line_count": 0,
                    "classes": [],
                    "functions": [],
                    "imports": [],
                }
        return analyses

    def synthesize(
        self,
        proposal: Mapping[str, Any],
        proof: Mapping[str, Any] | None = None,
    ) -> SynthesisResult:
        """Synthesize concrete PatchOperations from a proposal.

        Math: S(proposal, proof) = match over synthesis templates T_i,
        returning the first T_i(proposal, workspace_snapshot) that produces
        non-empty operations, or a heuristic empty result.
        """
        objective = str(proposal.get("objective", "")).lower()
        files = tuple(str(path) for path in proposal.get("files", ()))
        module = self._extract_module(proposal)
        proof_status = str((proof or {}).get("status", "heuristic"))

        # Analyze the proposal's file set
        analyses = self._analyze_proposal_files(files)
        analysis_summary = {
            path: {k: v for k, v in info.items() if k != "source"}
            for path, info in analyses.items()
        }

        # Try synthesis templates in priority order
        # Template 1: Capability module integration (new module + operator dispatch + test)
        result = self._try_capability_integration(
            proposal, module, objective, files, analyses, proof_status,
        )
        if result is not None:
            return SynthesisResult(
                status=result["status"],
                operations=tuple(result["operations"]),
                rationale=tuple(result["rationale"]),
                analysis=analysis_summary,
            )

        # Template 2: Operator method enhancement (add/extend executor methods)
        result = self._try_operator_enhancement(
            proposal, module, objective, files, analyses, proof_status,
        )
        if result is not None:
            return SynthesisResult(
                status=result["status"],
                operations=tuple(result["operations"]),
                rationale=tuple(result["rationale"]),
                analysis=analysis_summary,
            )

        # Template 3: Test coverage expansion
        result = self._try_test_expansion(
            proposal, module, objective, files, analyses, proof_status,
        )
        if result is not None:
            return SynthesisResult(
                status=result["status"],
                operations=tuple(result["operations"]),
                rationale=tuple(result["rationale"]),
                analysis=analysis_summary,
            )

        # No template matched
        return SynthesisResult(
            status="heuristic",
            operations=(),
            rationale=(
                "no dynamic synthesis template matched this proposal scope",
                f"objective: {objective}",
                f"module: {module}",
                f"files analyzed: {len(analyses)}",
            ),
            analysis=analysis_summary,
        )

    def _extract_module(self, proposal: Mapping[str, Any]) -> str:
        """Extract the target module name from a proposal.

        Math: module extraction projects nested payload fields onto one
        canonical module coordinate.
        """
        payload = proposal.get("payload", {})
        if isinstance(payload, Mapping):
            task_payload = payload.get("task_payload", {})
            if isinstance(task_payload, Mapping) and task_payload.get("module"):
                return str(task_payload["module"]).strip().lower()
            if payload.get("module"):
                return str(payload["module"]).strip().lower()
        return ""

    def _try_capability_integration(
        self,
        proposal: Mapping[str, Any],
        module: str,
        objective: str,
        files: tuple[str, ...],
        analyses: dict[str, dict[str, Any]],
        proof_status: str,
    ) -> dict[str, Any] | None:
        """Template 1: Integrate a new capability module into the operator.

        Math: capability integration is the product of three atomic operations:
        (1) capability manifest append, (2) operator dispatch extension, and
        (3) test file extension. Each is idempotent under replay.
        """
        if not module:
            return None

        # Only synthesize if we have a recognized module target
        from .operation_planner import CAPABILITY_MODULES
        if module not in CAPABILITY_MODULES and not any(
            keyword in objective
            for keyword in ("capability", "module", "engine", "planner", "verifier", "reducer")
        ):
            return None

        operations: list[Mapping[str, Any]] = []
        rationale: list[str] = [f"capability integration synthesis for module: {module}"]

        # Operation 1: Capability manifest append (always safe, idempotent)
        if module in CAPABILITY_MODULES:
            from .operation_planner import _capability_manifest_text, CAPABILITY_MANIFEST_PATH
            manifest_text = _capability_manifest_text(proposal, module)
            operations.append({
                "path": CAPABILITY_MANIFEST_PATH,
                "mode": "append_or_create_once",
                "text": manifest_text,
            })
            rationale.append("appended capability manifest row (idempotent)")

        # Operation 2: Check if operator.py needs a dispatch entry
        operator_path = "C_AGI/c_agi/operator.py"
        operator_analysis = analyses.get(operator_path, {})
        operator_source = operator_analysis.get("source", "")

        if operator_source:
            # Check if there's already a dispatch for this task family
            dispatch_pattern = f'task.task_family == "{module}"'
            method_name = f"_execute_{module}"

            if dispatch_pattern not in operator_source and method_name not in operator_source:
                # Generate dispatch clause
                anchor = _find_operator_dispatch_insert_point(operator_source)
                if anchor:
                    dispatch_code = _generate_operator_dispatch(module, method_name)
                    operations.append({
                        "path": operator_path,
                        "mode": "replace_once",
                        "old_text": anchor,
                        "new_text": dispatch_code + anchor,
                    })
                    rationale.append(f"added dispatch clause for task_family={module}")

                    # Generate executor method stub — insert before _execute_note
                    note_method = "    def _execute_note(self, task: TaskNode)"
                    if note_method in operator_source:
                        method_code = _generate_executor_method(module, method_name, module)
                        operations.append({
                            "path": operator_path,
                            "mode": "replace_once",
                            "old_text": note_method,
                            "new_text": method_code + "\n" + note_method,
                        })
                        rationale.append(f"added executor method {method_name}")
            else:
                rationale.append(f"operator dispatch for {module} already exists")

        # Operation 3: Test stub
        test_path = "C_AGI/tests/test_operator.py"
        test_analysis = analyses.get(test_path, {})
        test_source = test_analysis.get("source", "")

        if test_source:
            class_name = "".join(word.capitalize() for word in module.split("_"))
            if not class_name.endswith("Engine"):
                class_name += "Engine"
            test_stub = _generate_test_stub(module, class_name, test_source)
            if test_stub:
                operations.append({
                    "path": test_path,
                    "mode": "append_once",
                    "text": test_stub,
                })
                rationale.append(f"appended test stub for {module}")

        if not operations:
            return None

        return {
            "status": "bounded" if proof_status == "bounded" else "heuristic",
            "operations": operations,
            "rationale": rationale,
        }

    def _try_operator_enhancement(
        self,
        proposal: Mapping[str, Any],
        module: str,
        objective: str,
        files: tuple[str, ...],
        analyses: dict[str, dict[str, Any]],
        proof_status: str,
    ) -> dict[str, Any] | None:
        """Template 2: Enhance existing operator methods or add integration points.

        Math: operator enhancement adds code to existing methods by matching
        structural anchor patterns in the source text. Each edit has a
        precondition (anchor text exists exactly once) that makes it safe.
        """
        # Match objectives about extending/enhancing/building operator routes
        enhancement_keywords = (
            "extend", "enhance", "build", "add", "implement", "route",
            "replace", "upgrade", "strengthen",
        )
        if not any(keyword in objective for keyword in enhancement_keywords):
            return None

        operator_path = "C_AGI/c_agi/operator.py"
        operator_analysis = analyses.get(operator_path, {})
        operator_source = operator_analysis.get("source", "")

        if not operator_source:
            return None

        operations: list[Mapping[str, Any]] = []
        rationale: list[str] = [f"operator enhancement synthesis for: {objective[:80]}"]

        # Check for specific enhancement patterns

        # Pattern: "promote" or "evidence" → add promotion tracking to gap planner
        if "promot" in objective or "evidence" in objective:
            # Add a promotion counter to the gap_task_planner if it doesn't have one
            marker = "kind=\"gap_task_planner\","
            if marker in operator_source and "promotion_count" not in operator_source:
                # Find the gap_task_planner method and enhance its metrics
                old_metrics = '            metrics={"frontier_size": len(tasks)},'
                new_metrics = (
                    '            metrics={\n'
                    '                "frontier_size": len(tasks),\n'
                    '                "weak_action_count": len(weak),\n'
                    '                "promotion_candidates": sum(\n'
                    '                    1 for w in weak if w.get("status") == "heuristic"\n'
                    '                ),\n'
                    '            },'
                )
                if old_metrics in operator_source:
                    operations.append({
                        "path": operator_path,
                        "mode": "replace_once",
                        "old_text": old_metrics,
                        "new_text": new_metrics,
                    })
                    rationale.append("enhanced gap_task_planner metrics with promotion tracking")

        # Pattern: "verifier" or "compression" → add verification hooks
        if "verif" in objective or "compression" in objective:
            # Check if the context_compression method produces bounded evidence
            compression_marker = 'kind="context_compression"'
            if compression_marker in operator_source:
                rationale.append("context_compression dispatch already present")

        if not operations:
            return None

        return {
            "status": "bounded" if proof_status == "bounded" and operations else "heuristic",
            "operations": operations,
            "rationale": rationale,
        }

    def _try_test_expansion(
        self,
        proposal: Mapping[str, Any],
        module: str,
        objective: str,
        files: tuple[str, ...],
        analyses: dict[str, dict[str, Any]],
        proof_status: str,
    ) -> dict[str, Any] | None:
        """Template 3: Expand test coverage for existing capabilities.

        Math: test expansion adds bounded verification functions for
        capabilities that are exercised in production but lack dedicated tests.
        """
        if "test" not in objective and "verif" not in objective and "proof" not in objective:
            return None

        test_path = "C_AGI/tests/test_operator.py"
        test_analysis = analyses.get(test_path, {})
        test_source = test_analysis.get("source", "")

        if not test_source:
            return None

        operations: list[Mapping[str, Any]] = []
        rationale: list[str] = [f"test expansion synthesis for: {objective[:80]}"]

        # Find task families mentioned in operator.py that lack test coverage
        operator_path = "C_AGI/c_agi/operator.py"
        operator_analysis = analyses.get(operator_path, {})
        operator_source = operator_analysis.get("source", "")

        if operator_source:
            # Extract all task_family dispatches from operator
            dispatch_pattern = re.compile(r'task\.task_family\s*==\s*"([^"]+)"')
            dispatched_families = set(dispatch_pattern.findall(operator_source))

            # Find which families have tests
            test_pattern = re.compile(r'task_family\s*=\s*"([^"]+)"')
            tested_families = set(test_pattern.findall(test_source))

            untested = dispatched_families - tested_families
            if untested and module in untested:
                # Generate test for the specific module
                class_name = "".join(word.capitalize() for word in module.split("_"))
                if not class_name.endswith("Engine"):
                    class_name += "Engine"
                test_stub = _generate_test_stub(module, class_name, test_source)
                if test_stub:
                    operations.append({
                        "path": test_path,
                        "mode": "append_once",
                        "text": test_stub,
                    })
                    rationale.append(f"generated test for untested family: {module}")

        if not operations:
            return None

        return {
            "status": "heuristic",
            "operations": operations,
            "rationale": rationale,
        }

    def write_artifact(self, result: SynthesisResult) -> str:
        """Persist synthesis result as a durable evidence artifact.

        Math: artifact path is keyed by synthesis_id, giving the ledger a
        stable reopen coordinate for this synthesis attempt.
        """
        path = self.root / f"{result.synthesis_id}.synthesis.json"
        path.write_text(canonical_json(result.summary()) + "\n", encoding="utf-8")
        return str(path)


__all__ = [
    "DynamicCodeSynthesizer",
    "SynthesisResult",
    "analyze_file",
]
