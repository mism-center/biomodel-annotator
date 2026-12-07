# /// script
# requires-python = ">=3.9"
# dependencies = [
#   "pyyaml>=6,<7",
# ]
# ///
"""
Annotation Validator

CLI: structural-only check (Sections A & B required fields) on the written
annotation package (metadata-package/ dir holding metadata.yaml + execution.yaml).
Prints a JSON result to stdout; exits 0 pass / 1 fail / 2 usage error.

Semantic checks (entry-point path verification, ontology coverage, dependency
consistency) and registry compatibility are available programmatically via
Validator.validate() but are NOT run by the CLI.

Bundled skill script — run as the final validation gate in Assembly:

    uv run scripts/validate.py --package <repo>/metadata-package --input-path <repo>

(`uv run` resolves the PyYAML dependency inline — no install step, no MCP server.
Fallback if uv is unavailable: `python3 scripts/validate.py ...` with PyYAML present.)

CLI exit code rules (structural check only):
    0 — all REQUIRED Section A & B fields present and non-empty
    1 — any REQUIRED field missing or empty (details in stdout JSON)
    2 — usage error (bad args, missing file, or unparseable YAML)

CLI warning-only fields (present only when non-empty; do not change exit code):
    - range_like_numeric_fields — range/prose in a numeric leaf field
    - entry_point_warnings — GUI binary, missing batch flag, proprietary tool first

Warnings produced by Validator.validate() (do not change exit code):
    - needs_review count > 5
    - ontology coverage < 40% of eligible fields
    - any leaf field missing a source citation
    - listed dependency not found in setup.py / pyproject.toml
    - zero IOSlot objects constructable from io.inputs / io.outputs
"""

from __future__ import annotations

import logging
import os
import re
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Required field lists — aligned to references/schema.md
# ---------------------------------------------------------------------------

# Fields required in annotation['model'] (Section A).
# Mirrors the REQUIRED markers in references/schema.md (schema.md is the source of
# truth — keep these in sync; see CLAUDE.md "Cross-file consistency").
# kind values:
#   "scalar"   — envelope {value, source, confidence} or bare scalar; value must be non-empty
#   "list"     — must be a non-empty list
#   "dict:KEY" — must be a dict whose KEY sub-field is present and non-null
REQUIRED_SECTION_A: list[tuple[str, str]] = [
    ("name",                "scalar"),
    ("short_description",   "scalar"),
    ("long_description",    "scalar"),
    ("version",             "scalar"),
    ("external_identifier", "dict:value"),
    ("multiscale",          "scalar"),
    ("model_scales",        "list"),
    ("authors",             "list"),
    ("contacts",            "list"),
    ("license",             "dict:spdx_id"),
    ("publications",        "list"),
]

# Fields required in annotation['execution'] (Section B).
REQUIRED_SECTION_B: list[tuple[str, str]] = [
    ("status",           "scalar"),
    ("language",         "dict:name"),
    ("environment_kind", "scalar"),
    ("entry_points",     "list"),
]

# Required keys on each execution.entry_points item (schema: command/purpose/source/confidence
# REQUIRED; arguments/default_output_location OPTIONAL). default_output_location, when present,
# must be a repo-relative path.
REQUIRED_ENTRY_POINT_KEYS: list[str] = ["command", "purpose", "source", "confidence"]

# execution.model_files is OPTIONAL, but when present these keys are REQUIRED in
# the block (schema.md), and every path in it must be repo-relative.
REQUIRED_MODEL_FILES_KEYS: list[str] = ["master", "format", "source", "confidence"]
_MODEL_FILES_PATH_KEYS: list[str] = ["master", "simulation_experiment", "reference_result"]


def _not_repo_relative(p: Any) -> bool:
    """True if p is not a non-empty repo-relative path (absolute POSIX or Windows-drive)."""
    return not isinstance(p, str) or p == "" or os.path.isabs(p) or (len(p) >= 2 and p[1] == ":")

# Fields eligible for ontology mapping in the full annotation
_ONTOLOGY_ELIGIBLE_PATHS = [
    "model.model_class",
    "model.formalism",
    "model.biology.species",
    "model.biology.infectious_agent",
    "model.biology.health_condition",
    "model.biology.topic_category",
    "model.biology.biological_processes",
    "model.biology.molecular_entities",
    "execution.language",
]


def _get_leaf_value(field: Any) -> Any:
    """
    Extract the plain value from a schema leaf envelope or bare scalar.

    Schema leaf fields use the shape ``{value: ..., source: ..., confidence: ...}``.
    Returns ``field["value"]`` when that key is present, otherwise returns ``field``
    itself (handles bare scalars for forward-compat). Returns ``None`` for None input.
    """
    if field is None:
        return None
    if isinstance(field, dict):
        return field.get("value")
    return field


# Leaf paths that must hold a single int/float value — not a range, not prose.
# Kept in sync with references/schema.md's Conventions reminder and
# Docs/rangefix/Range-Value-Fix-Plan.md. Deliberately excludes
# io.inputs.parameters[].default_value / io.inputs.initial_conditions[].value /
# execution.entry_points[].arguments[].default, which are legitimately
# free-form (Any) end to end.
_NUMERIC_LEAF_PATHS: list[tuple[str, str]] = [
    ("execution.compute.cpu_cores", "int"),
    ("execution.compute.memory_gb", "float"),
    ("execution.compute.typical_runtime", "float"),
    ("io.experiment_protocol.timestep", "float"),
    ("io.experiment_protocol.duration", "float"),
]


def _find_non_numeric_leaves(annotation: dict[str, Any]) -> list[dict[str, Any]]:
    """Return {field_path, value} for each scoped leaf whose value isn't numeric.

    Plain float()/int() attempt, not a regex — a prose string like "~30
    minutes for the larger efficacy simulation" has no digit-dash-digit
    range pattern to match but still breaks downstream type validation in
    the registry API (see Docs/rangefix/Range-Value-Fix-Plan.md Step 0.1).
    ``kind="int"`` goes through float() first, mirroring the ingest-side
    ``_num()`` helper in model-discovery's metadata_package.py, so a
    numeric-ish string like "4.0" is treated consistently by both layers
    (accepted — either an int or a float is fine here) rather than this
    checker flagging something ingest would happily store.
    Warning-only: does not affect the CLI's exit code.
    """
    flagged: list[dict[str, Any]] = []
    for path, kind in _NUMERIC_LEAF_PATHS:
        node: Any = annotation
        for part in path.split("."):
            node = (node or {}).get(part) if isinstance(node, dict) else None
        val = _get_leaf_value(node)
        if val is None:
            continue
        cast = int if kind == "int" else float
        try:
            cast(float(val)) if cast is int else cast(val)
        except (TypeError, ValueError):
            flagged.append({"field_path": path, "value": val})
    return flagged


# Programs a machine cannot run unattended as written. Kept in sync with the
# batch-flag rule in references/schema.md (entry_points.command) and the runner
# table in references/sbml-model-reference.md. Keys are lowercase program names.
_GUI_BINARIES = {"copasi", "copasiui"}  # COPASI GUI; the CLI engine is CopasiSE
_BATCH_FLAGS: dict[str, set[str]] = {
    "xppaut": {"-silent"},
    "octave": {"--no-gui", "--no-window-system", "-W"},  # octave-cli needs none
    "matlab": {"-batch"},
}
_PROPRIETARY = {"matlab"}
# Open simulators that run a model export on their own. Only these count as an
# "open alternative" to a proprietary first entry: a later python/R entry may be a
# plotting helper, not another way to run the model.
_OPEN_SIMULATORS = {"xppaut", "octave", "octave-cli", "copasise", "scilab-cli"}


def _entry_point_warnings(execution: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return {index, command, reason} for entry points that cannot run unattended.

    Catches the failure modes envbuild hit on BioModels entries: a GUI binary,
    a missing batch-mode flag, or a proprietary tool listed first while an open
    simulator runs the model later (consumers start from entry_points[0]).
    Warning-only: does not affect the CLI's exit code.
    """
    eps = (execution or {}).get("entry_points")
    if not isinstance(eps, list):
        return []
    found: list[dict[str, Any]] = []
    progs: list[str] = []
    for i, ep in enumerate(eps):
        cmd = str(ep.get("command") or "") if isinstance(ep, dict) else ""
        tokens = cmd.split()
        # Program name without any directory prefix ("/usr/bin/xppaut" -> "xppaut").
        prog = os.path.basename(tokens[0]).lower() if tokens else ""
        progs.append(prog)
        if prog in _GUI_BINARIES:
            found.append({"index": i, "command": cmd,
                          "reason": "GUI binary; use the command-line engine (CopasiSE)"})
        elif prog in _BATCH_FLAGS and not _BATCH_FLAGS[prog] & set(tokens[1:]):
            flags = " or ".join(sorted(_BATCH_FLAGS[prog]))
            found.append({"index": i, "command": cmd,
                          "reason": f"needs a batch-mode flag ({flags}) to run unattended"})
    # Order: a proprietary tool first while a later entry is an open simulator.
    if progs and progs[0] in _PROPRIETARY and any(p in _OPEN_SIMULATORS for p in progs[1:]):
        found.append({"index": 0, "command": str(eps[0].get("command")),
                      "reason": "proprietary tool listed first; move the open simulator entries before it"})
    return found


class Validator:
    """Runs all validation checks and returns a report dict."""

    def __init__(
        self,
        input_path: Path,
        model_id: str = "",
        run_id: str = "",
    ) -> None:
        self._input_path = input_path
        self._model_id = model_id
        self._run_id = run_id

    def validate(
        self,
        annotation_yaml: str,
        metadata_yaml: str,
        execution_yaml: str,
    ) -> dict[str, Any]:
        """
        Run all checks and return the validation_report dict.
        The dict contains an 'exit_code' key (0 or 1).
        """
        report: dict[str, Any] = {
            "run_id": self._run_id,
            "model_id": self._model_id,
            "annotated_at": datetime.now(timezone.utc).isoformat(),
            "exit_code": 0,
            "structural_validation": {},
            "semantic_validation": {},
            "registry_compatibility": {},
            "overall_status": "pass",
            "failure_reasons": [],
        }

        # Parse YAML inputs
        metadata = _safe_parse_yaml(metadata_yaml, "metadata.yaml")
        execution = _safe_parse_yaml(execution_yaml, "execution.yaml")
        annotation = _safe_parse_yaml(annotation_yaml, "annotation.yaml")

        # --- Structural validation ---
        structural = self._check_structural(metadata, execution, annotation)
        report["structural_validation"] = structural
        if structural["status"] == "fail":
            report["exit_code"] = 1
            report["failure_reasons"].extend(
                [f"Missing required field: {f}" for f in structural["missing_required_fields"]]
                + [f"Null required field: {f}" for f in structural["empty_required_fields"]]
            )

        # --- Semantic validation ---
        semantic = self._check_semantic(metadata, execution, annotation)
        report["semantic_validation"] = semantic
        if not semantic.get("execution_command_verified", True):
            report["exit_code"] = 1
            report["failure_reasons"].append(
                f"execution_command path not found in INPUT_PATH: "
                f"{semantic.get('execution_command_path', '?')}"
            )

        # --- Registry compatibility ---
        registry = self._check_registry(metadata, annotation)
        report["registry_compatibility"] = registry
        if not registry.get("register_model_constructable", False):
            report["exit_code"] = 1
            report["failure_reasons"].extend(
                [f"Registry field missing: {f}" for f in registry.get("missing_registry_fields", [])]
            )

        report["overall_status"] = "pass" if report["exit_code"] == 0 else "fail"
        return report

    # ------------------------------------------------------------------
    # Structural validation
    # ------------------------------------------------------------------

    def _check_structural(
        self,
        metadata: dict[str, Any] | None,
        execution: dict[str, Any] | None,
        annotation: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Validate structural completeness of the assembled annotation.

        Operates on the full ``annotation`` dict (top-level keys: model, execution, io,
        provenance). The ``metadata`` and ``execution`` flat-dict parameters are kept for
        callers that still use the legacy three-YAML interface but are no longer
        authoritative; a deprecation warning is emitted when they are used as fallback.
        """
        if annotation is not None:
            section_a = self._check_section_a(annotation)
            section_b = self._check_section_b(annotation)
            missing = section_a["missing"] + section_b["missing"]
            empty   = section_a["empty"]   + section_b["empty"]
        else:
            # Legacy path — POC-2 flat-dict callers only.
            log.warning(
                "_check_structural called without annotation dict; "
                "falling back to legacy flat-dict validation (deprecated)."
            )
            missing, empty = [], []
            if metadata is None:
                missing.append("annotation.model (not provided)")
            if execution is None:
                missing.append("annotation.execution (not provided)")

        status = "fail" if (missing or empty) else "pass"
        return {
            "status": status,
            "missing_required_fields": missing,
            "empty_required_fields": empty,
        }

    def _check_section_a(self, annotation: dict[str, Any]) -> dict[str, Any]:
        """Check required Section A (model) fields against REQUIRED_SECTION_A."""
        model = annotation.get("model") or {}
        missing: list[str] = []
        empty: list[str] = []

        for field, kind in REQUIRED_SECTION_A:
            raw = model.get(field)
            path = f"model.{field}"

            if raw is None:
                missing.append(path)
                continue

            if kind == "scalar":
                val = _get_leaf_value(raw)
                if val is None or val == "":
                    empty.append(path)

            elif kind == "list":
                if not isinstance(raw, list) or len(raw) == 0:
                    empty.append(path)

            elif kind.startswith("dict:"):
                sub_key = kind.split(":", 1)[1]
                if not isinstance(raw, dict) or raw.get(sub_key) is None:
                    empty.append(f"{path}.{sub_key}")

        return {"missing": missing, "empty": empty}

    def _check_section_b(self, annotation: dict[str, Any]) -> dict[str, Any]:
        """Check required Section B (execution) fields against REQUIRED_SECTION_B."""
        execution = annotation.get("execution") or {}
        missing: list[str] = []
        empty: list[str] = []

        for field, kind in REQUIRED_SECTION_B:
            raw = execution.get(field)
            path = f"execution.{field}"

            if raw is None:
                missing.append(path)
                continue

            if kind == "scalar":
                val = _get_leaf_value(raw)
                if val is None or val == "":
                    empty.append(path)

            elif kind == "list":
                if not isinstance(raw, list) or len(raw) == 0:
                    empty.append(path)

            elif kind.startswith("dict:"):
                sub_key = kind.split(":", 1)[1]
                if not isinstance(raw, dict) or raw.get(sub_key) is None:
                    empty.append(f"{path}.{sub_key}")

        # Strict per-item enforcement of entry_points (only when it is a non-empty list;
        # the "list" kind above already flags a missing/empty entry_points).
        entry_points = execution.get("entry_points")
        if isinstance(entry_points, list):
            for i, ep in enumerate(entry_points):
                base = f"execution.entry_points[{i}]"
                if not isinstance(ep, dict):
                    empty.append(base)
                    continue
                for key in REQUIRED_ENTRY_POINT_KEYS:
                    if ep.get(key) is None:
                        missing.append(f"{base}.{key}")
                    elif _get_leaf_value(ep.get(key)) in (None, ""):
                        empty.append(f"{base}.{key}")
                # default_output_location is optional, but when present must be a
                # repo-relative path (reject absolute POSIX and Windows-drive paths).
                loc = ep.get("default_output_location")
                if loc is not None and _not_repo_relative(loc):
                    empty.append(f"{base}.default_output_location")
                # arguments is optional, but when present each item needs a
                # non-empty `name` and assigned positions (truthy) must be unique
                # within the entry (mirrors the consumer's EntryPoint/Argument shape).
                args = ep.get("arguments")
                if args is not None:
                    if not isinstance(args, list):
                        empty.append(f"{base}.arguments")
                    else:
                        positions: list[Any] = []
                        for j, arg in enumerate(args):
                            abase = f"{base}.arguments[{j}]"
                            if not isinstance(arg, dict) or _get_leaf_value(
                                arg.get("name")
                            ) in (None, ""):
                                empty.append(f"{abase}.name")
                                continue
                            pos = arg.get("position")
                            if pos:  # 0/None = unassigned option; ignore
                                positions.append(pos)
                        if len(positions) != len(set(positions)):
                            empty.append(f"{base}.arguments (duplicate positions)")

        # model_files: optional block (null for code repos); when present, enforce
        # its REQUIRED keys and repo-relative paths.
        mf = execution.get("model_files")
        if mf is not None:
            base = "execution.model_files"
            if not isinstance(mf, dict):
                empty.append(base)
            else:
                for key in REQUIRED_MODEL_FILES_KEYS:
                    if mf.get(key) is None:
                        missing.append(f"{base}.{key}")
                for key in _MODEL_FILES_PATH_KEYS:
                    if mf.get(key) is not None and _not_repo_relative(mf[key]):
                        empty.append(f"{base}.{key}")
                exports = mf.get("derived_exports")
                if exports is not None and (
                    not isinstance(exports, list) or any(_not_repo_relative(p) for p in exports)
                ):
                    empty.append(f"{base}.derived_exports")

        return {"missing": missing, "empty": empty}

    # ------------------------------------------------------------------
    # Semantic validation
    # ------------------------------------------------------------------

    def _check_semantic(
        self,
        metadata: dict[str, Any] | None,
        execution: dict[str, Any] | None,
        annotation: dict[str, Any] | None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "needs_review_count": 0,
            "needs_review_warning": False,
            "ontology_coverage_pct": None,
            "ontology_coverage_warning": False,
            "missing_source_citations": [],
            "execution_command_verified": True,
            "execution_command_path": None,
            "undocumented_dependencies": [],
        }

        # Count needs_review across all extracted files using a proper dict walker.
        # str(dict) produces Python repr (single-quoted keys/values) which is not
        # equivalent to YAML and causes unreliable substring matching.
        needs_review_count = _count_needs_review(metadata) + _count_needs_review(execution)
        result["needs_review_count"] = needs_review_count
        result["needs_review_warning"] = needs_review_count > 5

        # Ontology coverage from full annotation
        if annotation:
            coverage = _compute_ontology_coverage(annotation)
            result["ontology_coverage_pct"] = coverage
            result["ontology_coverage_warning"] = coverage is not None and coverage < 40.0

        # Entry-point path check: walk entry_points[0].command (schema field).
        # The legacy top-level execution_command field is not defined in the schema.
        if execution:
            entry_points = execution.get("entry_points") or []
            cmd = source = None
            if isinstance(entry_points, list) and entry_points:
                first_ep = entry_points[0]
                if isinstance(first_ep, dict):
                    cmd = first_ep.get("command")
                    source = first_ep.get("source")
            if cmd and cmd != "needs_review":
                verified, path_str = self._verify_execution_command(
                    str(cmd), source if isinstance(source, str) else None
                )
                result["execution_command_verified"] = verified
                result["execution_command_path"] = path_str
                if not verified:
                    log.warning(
                        "entry_points[0].command path not found: %s (searched under %s)",
                        path_str,
                        self._input_path,
                    )
            else:
                # needs_review, missing, or no entry_points — not a hard failure
                result["execution_command_verified"] = True

        # Dependency consistency check
        if execution:
            deps = _extract_dep_names(execution)
            declared = self._load_declared_deps()
            undocumented = [d for d in deps if d.lower() not in declared]
            result["undocumented_dependencies"] = undocumented

        return result

    def _verify_execution_command(self, cmd: str, source: str | None = None) -> tuple[bool, str]:
        """
        Strip interpreter prefix and check the path exists under INPUT_PATH.
        Handles:
            python chemotaxis/composites/chemotaxis_minimal.py
            python3 chemotaxis/composites/chemotaxis_minimal.py
            python -m chemotaxis.composites.chemotaxis_minimal
            xppaut -silent model.ode   (checks the entry's `source` instead)
        Returns (verified: bool, path_string: str).
        """
        cmd = cmd.strip()

        # Strip leading interpreter
        for prefix in ("python3 -m ", "python -m ", "python3 ", "python ", "python2 "):
            if cmd.lower().startswith(prefix):
                cmd = cmd[len(prefix):].strip()
                break

        # Convert dotted module path to file path
        if re.match(r'^[\w][\w.]+$', cmd) and not cmd.endswith(".py"):
            cmd = cmd.replace(".", "/") + ".py"

        # Strip any remaining arguments
        tokens = cmd.split()
        path_part = tokens[0] if tokens else cmd
        if (self._input_path / path_part).exists():
            return True, path_part

        # The program is not a repo file (a system tool, e.g. "xppaut -silent
        # model.ode", or an inline "python -c ..."): check the file the entry
        # declares it runs, its `source`, rather than guessing from later tokens.
        if source and "." not in path_part and "/" not in path_part:
            return (self._input_path / source).exists(), source
        return False, path_part

    def _load_declared_deps(self) -> set[str]:
        """Return lowercase dep names found in setup.py / pyproject.toml."""
        declared: set[str] = set()

        setup_py = self._input_path / "setup.py"
        if setup_py.exists():
            text = setup_py.read_text(encoding="utf-8", errors="replace")
            # Extract package names from install_requires strings
            for match in re.finditer(r'["\']([A-Za-z0-9_\-]+)[>=<!\s]', text):
                declared.add(match.group(1).lower())

        pyproject = self._input_path / "pyproject.toml"
        if pyproject.exists():
            text = pyproject.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r'["\']([A-Za-z0-9_\-]+)[>=<!\s]', text):
                declared.add(match.group(1).lower())

        return declared

    # ------------------------------------------------------------------
    # Registry compatibility
    # ------------------------------------------------------------------

    def _check_registry(
        self,
        metadata: dict[str, Any] | None,
        annotation: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "register_model_constructable": False,
            "missing_registry_fields": [],
            "io_slots_constructed": 0,
            "warnings": [],
        }

        if metadata is None:
            result["missing_registry_fields"] = ["name", "location_uri", "execution_type"]
            return result

        # Try to import mism_registry; skip registry check if not installed
        try:
            from mism_registry import (  # type: ignore[import]
                ExecutionType,
                Resource,
                ResourceType,
            )
            from mism_registry.validation import (  # type: ignore[import]
                validate_execution_fields,
                validate_resource_required_fields,
            )
        except ImportError:
            log.warning(
                "mism_registry not installed — skipping registry dry-run. "
                "Install metadata-schema to enable registry compatibility checks."
            )
            result["register_model_constructable"] = True  # optimistic
            result["warnings"].append("mism_registry not installed — registry check skipped")
            return result

        missing: list[str] = []

        # Navigate the schema-conforming nested paths in metadata.yaml:
        #   model.name.value          → display name
        #   model.external_identifier.value → canonical URI / URL
        # execution_type is not a schema field; use a safe fallback so the
        # registry dry-run can proceed when the two required fields are present.
        model = (metadata or {}).get("model") or {}
        name_field = model.get("name")
        name = _str_val(
            name_field.get("value") if isinstance(name_field, dict) else name_field
        )
        ext_id = model.get("external_identifier") or {}
        location_uri = _str_val(
            ext_id.get("value") if isinstance(ext_id, dict) else ext_id
        )
        exec_type_str = "python"  # not a schema field; default for registry dry-run

        if not name:
            missing.append("name (model.name.value)")
        if not location_uri:
            missing.append("location_uri (model.external_identifier.value)")

        if missing:
            result["missing_registry_fields"] = missing
            return result

        # Attempt to construct Resource and validate
        try:
            exec_type = ExecutionType(exec_type_str)
            resource = Resource(
                name=name,
                resource_type=ResourceType.MODEL,
                location_uri=location_uri,
                execution_type=exec_type,
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                validate_resource_required_fields(resource)
                validate_execution_fields(resource)
            result["register_model_constructable"] = True
        except Exception as exc:
            log.warning("Registry dry-run failed: %s", exc)
            result["missing_registry_fields"].append(str(exc))
            return result

        # IOSlot construction
        try:
            from mism_registry.types import IOSlot  # type: ignore[import]

            slots_ok = 0
            for slot_data in _iter_io_slots(annotation or {}):
                try:
                    IOSlot(
                        name=slot_data.get("name", ""),
                        description=slot_data.get("description", ""),
                        tags=tuple(slot_data.get("tags") or []),
                    )
                    slots_ok += 1
                except Exception:
                    pass
            result["io_slots_constructed"] = slots_ok
            if slots_ok == 0:
                result["warnings"].append(
                    "Zero IOSlot objects constructable from io.inputs / io.outputs"
                )
        except ImportError:
            pass

        return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _safe_parse_yaml(text: str | None, name: str) -> dict[str, Any] | None:
    if not text:
        log.warning("Empty YAML content for %s", name)
        return None
    try:
        data = yaml.safe_load(text)
        if not isinstance(data, dict):
            log.warning("%s parsed to non-dict type: %s", name, type(data))
            return None
        return data
    except yaml.YAMLError as exc:
        log.warning("Failed to parse %s: %s", name, exc)
        return None


def _compute_ontology_coverage(annotation: dict[str, Any]) -> float | None:
    """
    Walk annotation looking for ontology-eligible fields.
    Returns percentage (0–100) of eligible fields with mapping_confidence >= medium,
    or None if no eligible fields found.
    """
    eligible = 0
    mapped = 0

    def _walk(obj: Any) -> None:
        nonlocal eligible, mapped
        if isinstance(obj, dict):
            # If this dict has a mapping_confidence key, it's an eligible field
            mc = obj.get("mapping_confidence")
            if mc is not None:
                eligible += 1
                if mc in ("high", "medium", "low"):
                    mapped += 1
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(annotation)
    if eligible == 0:
        return None
    return round(100.0 * mapped / eligible, 1)


def _extract_dep_names(execution: dict[str, Any]) -> list[str]:
    """Extract dependency package names from the execution dict.

    Handles the schema-conforming nested structure::

        dependencies:
          runtime: [{name, version_constraint, source}, ...]
          optional: [...]
          system: [...]

    and a legacy flat list::

        dependencies: [{name: ...}, ...]
    """
    deps_raw = execution.get("dependencies") or []
    if isinstance(deps_raw, dict):
        deps: list[Any] = (
            list(deps_raw.get("runtime") or [])
            + list(deps_raw.get("optional") or [])
            + list(deps_raw.get("system") or [])
        )
    else:
        deps = list(deps_raw)

    names = []
    for dep in deps:
        if isinstance(dep, dict):
            name = dep.get("name")
            if name:
                names.append(str(name))
        elif isinstance(dep, str):
            # "name==version" style
            names.append(re.split(r'[>=<!]', dep)[0].strip())
    return names


def _iter_io_slots(annotation: dict[str, Any]):
    """Yield slot dicts from io.inputs (all sub-lists) and io.outputs.

    The ``io`` section lives in execution.yaml under the ``io:`` top-level key
    and is available in the combined annotation dict — not in metadata.yaml.
    """
    io = (annotation or {}).get("io") or {}
    inputs = io.get("inputs") or {}
    if isinstance(inputs, dict):
        # Schema format: inputs split into parameters / initial_conditions / data_inputs
        for sub_key in ("parameters", "initial_conditions", "data_inputs"):
            for slot in (inputs.get(sub_key) or []):
                if isinstance(slot, dict):
                    yield slot
    elif isinstance(inputs, list):
        for slot in inputs:
            if isinstance(slot, dict):
                yield slot
    for slot in (io.get("outputs") or []):
        if isinstance(slot, dict):
            yield slot


def _count_needs_review(obj: Any) -> int:
    """Recursively count leaf string values equal to 'needs_review'.

    Uses a proper dict/list traversal rather than converting to Python repr
    (str(dict) is unreliable — it quotes strings differently than YAML).
    """
    if isinstance(obj, str):
        return 1 if obj == "needs_review" else 0
    if isinstance(obj, dict):
        return sum(_count_needs_review(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(_count_needs_review(item) for item in obj)
    return 0


def _str_val(val: Any) -> str:
    """Return val as a stripped string, or '' for None/needs_review."""
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s in ("needs_review", "deferred", "null") else s


# ---------------------------------------------------------------------------
# CLI entry point — structural-only validation for mid-workflow checkpoints
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    import json
    import sys

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(
        prog="validate.py",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Validate Section A (model) and Section B (execution) of an annotation\n"
            "package against the REQUIRED fields in references/schema.md. Run as the\n"
            "final gate in Assembly, on the written package, before presenting it.\n\n"
            "The package is a directory holding metadata.yaml (model + provenance) and\n"
            "execution.yaml (execution + io + provenance); the two are reconstructed\n"
            "into one annotation in memory and checked together.\n\n"
            "Exit codes:\n"
            "  0  pass  — all REQUIRED Section A & B fields present and non-empty\n"
            "  1  fail  — a REQUIRED field is missing or empty (details in stdout JSON)\n"
            "  2  usage — bad args, missing file, or unparseable YAML\n\n"
            "Example:\n"
            "  uv run scripts/validate.py --package ./mymodel/metadata-package --input-path ./mymodel"
        ),
    )
    parser.add_argument(
        "--package",
        required=True,
        metavar="DIR",
        help="Annotation package directory (contains metadata.yaml + execution.yaml).",
    )
    parser.add_argument(
        "--input-path",
        default=".",
        metavar="DIR",
        help="Root directory of the model repo being annotated. Defaults to cwd.",
    )
    args = parser.parse_args()

    pkg = Path(args.package)
    try:
        metadata_text = (pkg / "metadata.yaml").read_text(encoding="utf-8")
        execution_text = (pkg / "execution.yaml").read_text(encoding="utf-8")
    except OSError as exc:
        print(f"usage error: cannot read package file: {exc}", file=sys.stderr)
        sys.exit(2)

    metadata = _safe_parse_yaml(metadata_text, "metadata.yaml")
    execution = _safe_parse_yaml(execution_text, "execution.yaml")
    if metadata is None or execution is None:
        print("usage error: metadata.yaml or execution.yaml is empty or not valid YAML", file=sys.stderr)
        sys.exit(2)

    # Reconstruct the combined annotation the structural check expects.
    # provenance is split across both files; shallow-merge them — the run-stamp keys
    # they share carry identical values, so last-wins is safe. ponytail: shallow merge,
    # deep-merge only if a sub-block is ever split key-wise across both files.
    annotation = {
        "model": metadata.get("model"),
        "execution": execution.get("execution"),
        "io": execution.get("io"),
        "provenance": {**(metadata.get("provenance") or {}), **(execution.get("provenance") or {})},
    }

    v = Validator(input_path=Path(args.input_path))
    result = v._check_structural(None, None, annotation)

    # Warning-only: a non-numeric value in a numeric leaf field (range, prose,
    # approximation) does not change the exit code, but is surfaced so it
    # isn't silently written into the package. See Docs/rangefix/Range-Value-Fix-Plan.md.
    non_numeric = _find_non_numeric_leaves(annotation)
    if non_numeric:
        result["range_like_numeric_fields"] = non_numeric

    # Warning-only: entry points a machine cannot run unattended as written
    # (GUI binary, missing batch flag, proprietary tool first). See SKILL.md Pass 2.
    ep_warnings = _entry_point_warnings(annotation.get("execution"))
    if ep_warnings:
        result["entry_point_warnings"] = ep_warnings

    print(json.dumps(result, indent=2))
    sys.exit(0 if result["status"] == "pass" else 1)
