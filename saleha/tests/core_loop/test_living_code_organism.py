"""
Unit tests for the Living Code Organism (LCO) Active Inference and SMT Immune Subsystems.
"""

from __future__ import annotations

import pytest

from saleha.core.loop.living_code_organism import (
    ASTChromosome,
    FreeEnergyMetabolicLoop,
    LivingCodeOrganism,
    SMTImmuneDefense,
)


def test_ast_chromosome_transcription() -> None:
    code = """
def process_data(items: list) -> int:
    return len(items)

class DataHandler:
    def execute(self) -> None:
        pass
"""
    chromosome = ASTChromosome(code)
    assert "fn_process_data" in chromosome.loci
    assert "cls_DataHandler" in chromosome.loci
    assert chromosome.loci["fn_process_data"].locus_type == "function"
    assert chromosome.loci["cls_DataHandler"].locus_type == "class"
    assert "len(items)" in chromosome.to_source()


def test_free_energy_metabolism() -> None:
    loop = FreeEnergyMetabolicLoop()
    # Perfect homeostasis: 0 failures, 0 exceptions, normal complexity
    f_healthy = loop.calculate_free_energy(test_failures=0, exceptions=0, ast_nodes=50)
    assert f_healthy == 0.0

    # Perturbed state: 2 test failures and 1 crash
    f_perturbed = loop.calculate_free_energy(test_failures=2, exceptions=1, ast_nodes=50)
    assert f_perturbed >= 45.0


def test_smt_immune_antigen_and_antibody_synthesis() -> None:
    code = """
def divide_values(a: int, b: int) -> int:
    return a // b
"""
    organism = LivingCodeOrganism(code)
    state = organism.diagnose_metabolism(test_failures=1)
    assert not state.is_healthy
    assert any("UNGUARDED_DIVISOR:b" in ag for ag in state.antigens_identified)

    # Trigger active inference biological healing
    antibodies = organism.trigger_homeostatic_healing()
    assert len(antibodies) >= 1
    assert antibodies[0].z3_proved is True
    assert "b == 0" in antibodies[0].invariant_code

    # Verify healed chromosomal genome contains the antibody guard
    healed_code = organism.to_source()
    assert "raise ValueError('b must not be zero')" in healed_code

    # Execute healed code to physically verify antibody defense
    ns: dict = {}
    exec(healed_code, ns)  # saleha: allow-exec
    fn = ns["divide_values"]
    assert fn(10, 2) == 5

    # Passing b = 0 should now be safely caught by the antibody
    with pytest.raises(ValueError, match="b must not be zero"):
        fn(10, 0)
