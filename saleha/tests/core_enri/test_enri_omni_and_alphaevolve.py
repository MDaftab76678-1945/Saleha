"""Tests for AlphaEvolve algorithm tournament and Saleha Omni Studio."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.enri import (
    SalehaOmniStudio,
    evolve_algorithm_with_llm,
    run_algorithm_tournament,
)


def test_alphaevolve_tournament_picks_fastest_passing_algorithm() -> None:
    baseline = "def sum_sq(n: int) -> int:\n    return sum(i * i for i in range(n))\n"
    fast = "def sum_sq(n: int) -> int:\n    return (n - 1) * n * (2 * n - 1) // 6\n"
    broken = "def sum_sq(n: int) -> int:\n    return 0\n"
    bench = (
        "from alg import sum_sq\n"
        "assert sum_sq(10) == 285\n"
        "for _ in range(500):\n"
        "    assert sum_sq(2000) == 2664667000\n"
    )

    res = run_algorithm_tournament(
        module_name="alg",
        baseline_source=baseline,
        candidates=[("broken", broken), ("closed_form", fast)],
        bench_script=bench,
    )
    assert res.candidates_tested == 3
    assert res.candidates_passed == 2
    assert res.winner_label == "closed_form"
    assert res.winner_ms <= res.baseline_ms


def test_saleha_omni_studio_multimodal_and_science(tmp_path: Path) -> None:
    studio = SalehaOmniStudio()

    img = studio.generate_image("enri quantum lattice", tmp_path / "art.png", fmt="png")
    assert img.success is True
    assert (tmp_path / "art.png").is_file()

    wav = studio.synthesize_audio_wav(tmp_path / "chord.wav")
    assert wav.output_path.is_file()
    assert wav.bytes_written > 100

    scene = studio.synthesize_3d_scene("neural topology dashboard")
    assert scene.webxr_ready is True
    assert "Canvas" in scene.code

    prot = studio.analyze_protein_sequence("MVLSPADKTNVKAAW")
    assert prot.length == 15
    assert prot.molecular_weight_da > 1000.0

    ik = studio.solve_robotics_2dof_ik(1.2, 0.9, link1=1.0, link2=1.0)
    assert ik.reachable is True
    assert ik.end_effector_error < 1e-6

    unreachable = studio.solve_robotics_2dof_ik(5.0, 5.0, link1=1.0, link2=1.0)
    assert unreachable.reachable is False

    wx = studio.estimate_weather_physics(temp_c=5.0, humidity_pct=70.0, wind_kmh=20.0)
    assert wx.dewpoint_c < 5.0
    assert wx.wind_chill_c < 5.0

    runner = CliRunner()
    cli_res = runner.invoke(cli, ["enri", "omni", "--json"])
    assert cli_res.exit_code == 0
    payload = json.loads(cli_res.output)
    assert payload["robotics_ik"]["reachable"] is True


def test_animated_svg_llm_alphaevolve_and_local_only_guards(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    studio = SalehaOmniStudio()
    anim = studio.synthesize_animated_svg(tmp_path / "anim.svg", "enri pulse")
    assert anim.is_file()
    assert "<animateTransform" in anim.read_text(encoding="utf-8")

    missing_vis = studio.analyze_image_with_vision(tmp_path / "missing.png")
    assert missing_vis.ok is False
    assert "missing_image" in missing_vis.error

    monkeypatch.setenv("SALEHA_LOCAL_ONLY", "1")  # type: ignore[attr-defined]
    af = studio.fetch_alphafold_prediction("P69905")
    wx_live = studio.fetch_live_weather(28.61, 77.20)
    assert af.ok is False and af.error == "blocked_under_SALEHA_LOCAL_ONLY"
    assert wx_live.ok is False and wx_live.error == "blocked_under_SALEHA_LOCAL_ONLY"

    base = "def sq_sum(n: int) -> int:\n    return sum(i * i for i in range(n))\n"
    bench = "from alg2 import sq_sum\nassert sq_sum(10) == 285\n"
    tourn = evolve_algorithm_with_llm(
        module_name="alg2",
        baseline_source=base,
        bench_script=bench,
        generator_fn=lambda _p: (
            "```python\ndef sq_sum(n: int) -> int:\n    return (n - 1) * n * (2 * n - 1) // 6\n```"
        ),
        num_candidates=1,
    )
    assert tourn.candidates_passed == 2
    assert tourn.winner_label in ("baseline", "llm_cand_1")
