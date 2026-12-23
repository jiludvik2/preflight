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
        (
            "test_check_artifact.py",
            "test_adr_headings_missing_extra_duplicate_and_out_of_order",
        ),
        (
            "test_check_artifact.py",
            "test_premises_and_recommended_by_frontmatter_policies",
        ),
        (
            "test_check_artifact_cross.py",
            "test_premises_unconfirmed_stale_cycles_amendments_and_draft_overlay",
        ),
        ("independent-review-cases.md", "multi-decision bundling"),
        ("modelling-consistency-cases.md", "ADR decomposition"),
    ),
    "P1-2_source_input_provenance": (("independent-review-cases.md", "source field"),),
    "P1-3_incident_overfitting": (("requirements-review-cases.md", "non-normative"),),
    "P1-4_migration_or_plan_as_durable_design": (
        (
            "test_check_artifact.py",
            "test_design_amendment_cross_check_targets",
        ),
        ("modelling-consistency-cases.md", "durable-contract two-part split"),
        ("independent-review-cases.md", "caller rewiring"),
    ),
    "P1-5_ungrounded_domain_acquisition_and_provenance": (
        (
            "test_check_artifact.py",
            "test_open_questions_frontmatter_lifecycle_and_coverage_isolation",
        ),
        ("modelling-consistency-cases.md", "negative coverage limits"),
        ("modelling-consistency-cases.md", "skip the"),
        ("independent-review-cases.md", "open_questions"),
    ),
    "P1-6_implementation_detail_and_companion_amendments": (
        ("independent-review-cases.md", "companion amendments"),
        ("independent-review-cases.md", "change-invariance"),
        ("modelling-consistency-cases.md", "change-invariance"),
        ("modelling-consistency-cases.md", "companion amendments"),
    ),
    "P1-7_model_fidelity_and_topology_hygiene": (
        (
            "test_check_mermaid.py",
            "test_c4_context_birel_check_and_cross_domain_near_misses",
        ),
        ("modelling-consistency-cases.md", "competency queries"),
        ("modelling-consistency-cases.md", "discretionary"),
        ("modelling-consistency-cases.md", "data-visibility scope"),
        ("modelling-consistency-cases.md", "message-bus hub"),
        ("modelling-consistency-cases.md", "cylinders"),
        ("modelling-consistency-cases.md", "reversed data-flow read arrows"),
        ("modelling-consistency-cases.md", "store-paradigm fit"),
        ("modelling-consistency-cases.md", "authoritative transactional state"),
        ("modelling-consistency-cases.md", "exact identifier parity"),
        ("independent-review-cases.md", "overlap evasion"),
        ("independent-review-cases.md", "illustrative overviews"),
        ("independent-review-cases.md", "local workarounds"),
        ("independent-review-cases.md", "cylinders"),
        ("independent-review-cases.md", "reversed data-flow read arrows"),
    ),
    "P1-8_god_designs_and_catalogue_seams": (
        ("modelling-consistency-cases.md", "split triggers"),
        ("modelling-consistency-cases.md", "ownership partition matrix"),
        ("independent-review-cases.md", "split triggers"),
        ("independent-review-cases.md", "cross-seam pass"),
        ("independent-review-cases.md", "dropped delegation"),
        ("independent-review-cases.md", "40-word"),
    ),
    "P1-9_arch_technology_authority_drift": (
        ("modelling-consistency-cases.md", "Technology authority table"),
        ("modelling-consistency-cases.md", "ADR index"),
    ),
    "P2-1_opaque_id_in_workflows_and_prose": (
        ("independent-review-cases.md", "opaque internal codes"),
    ),
    "P2-2_underspecified_or_trivial_decision_tables": (
        (
            "test_check_artifact.py",
            "test_typed_decision_table_contract_and_untyped_markdown",
        ),
        (
            "test_check_artifact.py",
            "test_first_hit_policy_shadowing_and_literal_any_enum",
        ),
        ("modelling-consistency-cases.md", "disjunct binary rules"),
        ("independent-review-cases.md", "disjunct binary rules"),
    ),
    "P2-3_unapproved_abstract_labels_and_shorthand": (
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
