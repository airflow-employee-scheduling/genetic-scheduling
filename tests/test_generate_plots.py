"""Smoke testy dla plots/generate_plots.py.

Używa syntetycznych CSV-ek (nie live results/), żeby test był hermetyczny i szybki.
Sprawdza:
- per-scenariusz: 5 PNG-ów × każdy scenariusz w danych,
- międzyscenariuszowe: 2 PNG-i (porównanie szybki vs miesięczny),
- DAG-level: 2 PNG-i z dag_runs.csv.
"""
from pathlib import Path

import pandas as pd
import pytest

from plots.generate_plots import (
    PER_SCENARIO_PLOTS,
    generate_all_plots,
    load_dag_runs,
    load_results,
)


def _write_experiment_csv(path: Path, implementation: str, scenarios: list[str]) -> None:
    rows = []
    for scenario in scenarios:
        for population_size in (30, 60):
            for generations in (40, 80):
                rows.append({
                    "implementacja": implementation,
                    "identyfikator_eksperymentu": f"{scenario[:3]}_p{population_size}_g{generations}",
                    "nazwa_scenariusza": scenario,
                    "rozmiar_populacji": population_size,
                    "liczba_generacji": generations,
                    "wspolczynnik_mutacji": 0.1,
                    "wspolczynnik_krzyzowania": 0.7,
                    "ziarno_losowe": 42,
                    "najlepsza_generacja": 5,
                    "czas_wykonania_sekundy": 0.1 if implementation == "natywna" else 0.3,
                    "status": "sukces",
                    "komunikat_bledu": "",
                    "znacznik_czasu": "2026-01-01T00:00:00+00:00",
                    "kara_calkowita": 0.5 * population_size / 30,
                    "kara_ograniczen_twardych": 0.0,
                    "kara_ograniczen_miekkich": 0.5 * population_size / 30,
                    "kara_sprawiedliwosci": 0.5 * population_size / 30,
                })
    pd.DataFrame(rows).to_csv(path, index=False)


def _write_dag_runs_csv(path: Path) -> None:
    pd.DataFrame([
        {
            "identyfikator_uruchomienia": "smoke_native",
            "dag_id": "native_employee_scheduling_dag",
            "implementacja": "natywna",
            "plik_eksperymentow": "experiments.json",
            "plik_scenariusza": "default_scenario.json",
            "liczba_eksperymentow": 6,
            "czas_startu": "2026-01-01T00:00:00+00:00",
            "czas_zakonczenia": "2026-01-01T00:00:15+00:00",
            "czas_calego_daga_sekundy": 15.0,
            "liczba_sukcesow": 6,
            "liczba_bledow": 0,
            "najlepsza_kara_calkowita": 0.5,
            "srednia_kara_calkowita": 0.7,
        },
        {
            "identyfikator_uruchomienia": "smoke_rest",
            "dag_id": "rest_employee_scheduling_dag",
            "implementacja": "REST",
            "plik_eksperymentow": "experiments.json",
            "plik_scenariusza": "default_scenario.json",
            "liczba_eksperymentow": 6,
            "czas_startu": "2026-01-01T00:00:30+00:00",
            "czas_zakonczenia": "2026-01-01T00:00:50+00:00",
            "czas_calego_daga_sekundy": 20.0,
            "liczba_sukcesow": 6,
            "liczba_bledow": 0,
            "najlepsza_kara_calkowita": 0.5,
            "srednia_kara_calkowita": 0.7,
        },
    ]).to_csv(path, index=False)


def test_load_results_filters_to_successful_rows_only(tmp_path: Path):
    csv_path = tmp_path / "native_results.csv"
    pd.DataFrame([
        {"implementacja": "natywna", "identyfikator_eksperymentu": "ok",
         "status": "sukces", "kara_calkowita": 1.0, "nazwa_scenariusza": "x"},
        {"implementacja": "natywna", "identyfikator_eksperymentu": "zepsute",
         "status": "blad", "kara_calkowita": "", "nazwa_scenariusza": "x"},
    ]).to_csv(csv_path, index=False)

    df = load_results(tmp_path)
    assert list(df["identyfikator_eksperymentu"]) == ["ok"]


def test_load_results_raises_when_no_csv_present(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_results(tmp_path)


def test_load_dag_runs_returns_empty_when_missing(tmp_path: Path):
    assert load_dag_runs(tmp_path).empty


def test_generate_plots_per_scenario_and_cross_scenario(tmp_path: Path):
    """Z 2 scenariuszami w danych dostaniemy 5×2 per-scenariusz +
    2 międzyscenariuszowe + 2 dag-level = 14 wykresów."""
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    output_dir = tmp_path / "plots"

    scenarios = ["scenariusz_szybki", "scenariusz_miesieczny_test"]
    _write_experiment_csv(results_dir / "native_results.csv", "natywna", scenarios)
    _write_experiment_csv(results_dir / "rest_results.csv", "REST", scenarios)
    _write_dag_runs_csv(results_dir / "dag_runs.csv")

    written = generate_all_plots(results_dir, output_dir)
    names = {path.name for path in written}

    # 5 per-scenario plot definitions × 2 scenarios = 10 plików.
    per_scenario_count = len(PER_SCENARIO_PLOTS) * len(scenarios)
    assert per_scenario_count == 10
    for plot_name, _ in PER_SCENARIO_PLOTS:
        for scenario in scenarios:
            assert f"{plot_name}__{scenario}.png" in names

    # Międzyscenariuszowe + DAG-level.
    assert "scenario_quick_vs_monthly.png" in names
    assert "monthly_avg_experiment_time.png" in names
    assert "dag_duration_native_vs_rest.png" in names
    assert "dag_duration_vs_experiment_count.png" in names

    for path in written:
        assert path.exists() and path.stat().st_size > 0
