"""Keep test-quality smell codes single-sourced and their eval coverage two-sided.

The catalog claims 1:1 alignment with each rubric's §5; this test makes that
claim checkable, resolves every code the golden corpus cites, and requires each
environment and synchronization pitfall code to have a case that expects it and
a case that must not raise it.
"""

import re
import unittest

from tests.surface_test_lib import REPO_ROOT, read, read_jsonl, section

SKILL = REPO_ROOT / "souroldgeezer-audit/skills/test-quality-audit"
CATALOG = SKILL / "references/smell-catalog.md"
EXTENSIONS = SKILL / "references/extensions"
CORPUS = "souroldgeezer-audit/skills/test-quality-audit/references/golden-corpus/test-quality-audit-cases.jsonl"
AUDIT_BEHAVIORS = "souroldgeezer-audit/skills/test-quality-audit/references/evals/behavior-cases.jsonl"
QUALITY_REFERENCE = REPO_ROOT / "souroldgeezer-audit/docs/quality-reference"

CODE = r"(?:SH-)?(?:[IE]-)?(?:HC|LC|POS)-[A-Z]?\d+"
CITED_FIELDS = (
    "expected_smells",
    "expected_positives",
    "forbidden_smells",
    "expected_suite_health_smells",
    "expected_suite_health_positives",
)
ENVIRONMENT_AND_SYNCHRONIZATION_CODES = (
    "HC-12",
    "HC-13",
    "HC-14",
    "HC-15",
    "LC-13",
    "I-HC-A12",
    "I-HC-A13",
    "I-HC-A14",
    "I-LC-7",
    "E-HC-F12",
    "SH-HC-8",
)


def catalog_codes() -> set[str]:
    text = read(CATALOG.relative_to(REPO_ROOT).as_posix())
    return set(re.findall(rf"^`({CODE}|Gap-[A-Za-z]+)` — ", text, re.M))


def extension_codes() -> set[str]:
    codes: set[str] = set()
    for path in EXTENSIONS.rglob("*.md"):
        codes.update(re.findall(r"^#{2,4} `([a-z]+\.[A-Za-z0-9-]+)`", path.read_text(encoding="utf-8"), re.M))
    return codes


def cited(case: dict) -> list[str]:
    return [code for field in CITED_FIELDS for code in case.get(field, [])]


def numbered_items(text: str) -> int:
    return len(re.findall(r"^\d+\. ", text, re.M))


class SmellCatalogParityTest(unittest.TestCase):
    def test_every_code_the_corpus_cites_is_defined(self) -> None:
        core, extension = catalog_codes(), extension_codes()
        for case in read_jsonl(CORPUS):
            for code in cited(case):
                with self.subTest(case=case["id"], code=code):
                    self.assertTrue(code in (extension if "." in code else core), f"{code} is undefined")

    def test_unit_rubric_lists_one_item_per_catalog_code(self) -> None:
        unit = read((QUALITY_REFERENCE / "unit-testing.md").relative_to(REPO_ROOT).as_posix())
        codes = catalog_codes()
        for heading, prefix in (
            ("### 5.1 High-confidence smells", "HC-"),
            ("### 5.2 Low-confidence smells", "LC-"),
            ("### 5.3 Positive signals", "POS-"),
        ):
            with self.subTest(section=heading):
                expected = sum(1 for code in codes if re.fullmatch(rf"{prefix}\d+", code))
                self.assertEqual(expected, numbered_items(section(unit, heading)))

    def test_integration_and_e2e_rubrics_define_the_catalog_codes(self) -> None:
        # Integration positives are an uncoded numbered list, so they are matched by count.
        lanes = (("integration-testing.md", "I"), ("e2e-testing.md", "E"))
        for name, lane in lanes:
            rubric = read((QUALITY_REFERENCE / name).relative_to(REPO_ROOT).as_posix())
            signals = section(rubric, "## 5. Detectable signals")
            pattern = rf"{lane}-(?:HC|LC|POS)-[A-Z]?\d+"
            catalog = {code for code in catalog_codes() if re.fullmatch(pattern, code)}
            coded = set(re.findall(rf"^\d+\. \*\*`({pattern})`\*\*", signals, re.M))
            with self.subTest(rubric=name):
                if lane == "I":
                    positives = {code for code in catalog if code.startswith("I-POS-")}
                    self.assertEqual(catalog - positives, coded)
                    self.assertEqual(len(positives), numbered_items(section(signals, "### 5.4 Positive signals")))
                else:
                    self.assertEqual(catalog, coded)

    def test_environment_and_synchronization_codes_have_two_sided_cases(self) -> None:
        cases = read_jsonl(CORPUS)
        for code in ENVIRONMENT_AND_SYNCHRONIZATION_CODES:
            with self.subTest(code=code):
                expected = [
                    case["id"] for case in cases
                    if code in case.get("expected_smells", []) + case.get("expected_suite_health_smells", [])
                ]
                forbidden = [case["id"] for case in cases if code in case.get("forbidden_smells", [])]
                self.assertTrue(expected, f"no case expects {code}")
                self.assertTrue(forbidden, f"no case forbids {code}")

    def test_deep_determinism_covers_inventory_and_changed_conditions(self) -> None:
        behaviors = {case["id"]: case for case in read_jsonl(AUDIT_BEHAVIORS)}
        case = behaviors["test-quality-behavior-environment-perturbation"]
        checks = " ".join(case["required_checks"])
        self.assertIn("changed conditions", checks)
        self.assertIn("inventory", checks)


if __name__ == "__main__":
    unittest.main()
