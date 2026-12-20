"""Maintainer enforcement matrix mapping recurring Preflight mistake classes to tests."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent

# Each recurring mistake class maps to one or more concrete test methods or review-case
# fixtures proving the guardrail exists outside always-loaded runtime skill prose.
ENFORCEMENT_MATRIX: dict[str, tuple[tuple[str, str], ...]] = {
    "P0-1_single_context_bias": (("independent-review-cases.md", "variation-axis"),),
    "P0-2_ungrounded_entities_and_m2m": (
        ("test_check_mermaid.py", "test_erd_and_class_diagram_structural_lints"),
        ("modelling-consistency-cases.md", "native external grain"),
    ),
    "P1-1_adr_atomicity_and_decision_purity": (
        ("test_check_artifact.py", "test_adr_decision_purity_and_historical_gating"),
        ("test_check_artifact.py", "test_adr_multi_decision_and_alternatives_minimum"),
        ("modelling-consistency-cases.md", "ADR decomposition"),
    ),
    "P1-2_source_input_provenance": (("independent-review-cases.md", "source field"),),
    "P1-3_incident_overfitting": (("requirements-review-cases.md", "non-normative"),),
    "P1-4_migration_or_plan_as_durable_design": (
        (
            "test_durable_scope.py",
            "test_transient_execution_headings_catch_incidents_and_allow_steady_state",
        ),
        (
            "test_durable_scope.py",
            "test_transient_delivery_ids_and_section_skips",
        ),
        (
            "test_durable_scope.py",
            "test_design_amendment_checks_and_cross_check_glossary",
        ),
        ("test_check_artifact.py", "test_design_amendment_cross_check_targets"),
        ("modelling-consistency-cases.md", "durable-contract two-part split"),
        ("independent-review-cases.md", "caller rewiring"),
    ),
    "P2-1_opaque_id_in_workflows_and_prose": (
        ("test_check_mermaid.py", "test_opaque_id_in_workflow_and_rfc_exemption"),
        ("independent-review-cases.md", "opaque internal codes"),
    ),
    "P2-2_underspecified_or_trivial_decision_tables": (
        (
            "test_check_artifact.py",
            "test_typed_decision_table_contract_and_untyped_markdown",
        ),
        ("modelling-consistency-cases.md", "disjunct binary rules"),
        ("independent-review-cases.md", "disjunct binary rules"),
    ),
    "P2-3_unapproved_abstract_labels_and_shorthand": (
        (
            "test_placeholder_labels.py",
            "test_unapproved_placeholder_labels_and_approved_term_paths",
        ),
        (
            "test_placeholder_labels.py",
            "test_glossary_cli_and_cross_check_isolation",
        ),
        (
            "test_placeholder_labels.py",
            "test_placeholder_edge_cases_prefix_headings_comments_and_zero",
        ),
        (
            "test_placeholder_labels.py",
            "test_h3_as_built_exemption_and_accepted_glossary_isolation",
        ),
        (
            "test_check_mermaid.py",
            "test_placeholder_labels_in_mermaid_workflows_and_approved_terms",
        ),
        ("independent-review-cases.md", "approved abstract terms"),
    ),
    "P3-1_cold_reader_diagrams_tables_and_leadins": (
        ("independent-review-cases.md", "table headers"),
    ),
}


def _defined_test_functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    }


class EnforcementMatrixTests(unittest.TestCase):
    def test_every_mistake_class_maps_to_real_tests_or_cases(self) -> None:
        self.assertGreaterEqual(len(ENFORCEMENT_MATRIX), 8)
        for mistake_class, targets in ENFORCEMENT_MATRIX.items():
            self.assertTrue(targets, f"{mistake_class} has no enforcement targets")
            for filename, marker in targets:
                path = TESTS_DIR / filename
                self.assertTrue(
                    path.is_file(),
                    f"{mistake_class}: missing target file {filename}",
                )
                if path.suffix == ".py":
                    self.assertIn(
                        marker,
                        _defined_test_functions(path),
                        f"{mistake_class}: test function {marker!r} missing from {filename}",
                    )
                else:
                    content = path.read_text(encoding="utf-8").lower()
                    self.assertIn(
                        marker.lower(),
                        content,
                        f"{mistake_class}: marker {marker!r} missing from {filename}",
                    )


if __name__ == "__main__":
    unittest.main()
