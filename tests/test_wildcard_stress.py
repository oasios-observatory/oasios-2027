"""Tests for Session 11: wild-card perturbation library, coherence check, and archetype robustness profile."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from analysis.pdf_report import generate_pdf_report
from analysis.wildcard_stress import (
    apply_perturbation,
    evaluate_perturbed_coherence,
    load_wildcards,
)
from main import main as cli_main
from parameter_engine.consistency_matrix import load_consistency_matrix
from parameter_engine.parameter_validator import ParameterValidator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


def test_perturbation_creating_inconsistent_pair_recorded_with_pair_named() -> None:
    wildcards = load_wildcards("config/wildcards.yaml")
    wc2 = next(w for w in wildcards if w["id"] == "wc_ex_2_discontinuous_soft_conflict")
    matrix = load_consistency_matrix("config/consistency_matrix.yaml")
    validator = ParameterValidator()

    base = SpeculativeParameterGenerator().generate_parameters(random_seed=42)
    _, perturbed = apply_perturbation(base, wc2)
    ev = evaluate_perturbed_coherence(perturbed, matrix=matrix, validator=validator)

    assert ev["coherence_status"] == "incoherent"
    assert any(
        "discontinuous" in b["pair"] and "soft_multi_decade" in b["pair"]
        for b in ev["broken_pairs"]
    )


def test_original_parameter_set_not_modified() -> None:
    wildcards = load_wildcards("config/wildcards.yaml")
    base = SpeculativeParameterGenerator().generate_parameters(random_seed=100)
    before = json.dumps(base, sort_keys=True)

    for wc in wildcards:
        orig_copy, perturbed = apply_perturbation(base, wc)
        assert json.dumps(base, sort_keys=True) == before
        assert json.dumps(orig_copy, sort_keys=True) == before
        assert json.dumps(perturbed, sort_keys=True) != before


def test_no_llm_calls_in_wildcard_module() -> None:
    banned = re.compile(
        r"\b(OllamaClient|forecast\w*|predict\w*|validated)\b", re.IGNORECASE
    )
    for cf in (
        "analysis/wildcard_stress.py",
        "database/repositories/wildcard_repository.py",
        "interface/wildcards_view.py",
        "config/wildcards.yaml",
    ):
        for i, line in enumerate(Path(cf).read_text(encoding="utf-8").splitlines(), 1):
            assert not banned.search(line), f"Disallowed term in {cf}:{i}: {line}"


def test_running_twice_gives_identical_results_and_stress_test_report(
    tmp_path: Path, capsys
) -> None:
    real_db = Path("data/oasios.db")
    if not real_db.exists():
        return
    tmp_path.mkdir(parents=True, exist_ok=True)
    copy_db = tmp_path / "oasios_copy_015.db"
    shutil.copy2(real_db, copy_db)

    rc1 = cli_main(["wildcards", "run", "--db-path", str(copy_db)])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)

    rc2 = cli_main(["wildcards", "run", "--db-path", str(copy_db)])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)

    assert out1["n_scenarios"] > 0
    assert out1["n_wildcards"] == 3
    assert out1["robustness_profile"] == out2["robustness_profile"]

    pdf_out = tmp_path / "stress_test.pdf"
    generate_pdf_report(
        pdf_out, db_path=copy_db, sections=["stress_test"], allow_dirty=True
    )
    assert pdf_out.exists() and pdf_out.stat().st_size > 0
