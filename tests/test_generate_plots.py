"""Smoke testy dla plots/generate_plots.py.

Używa syntetycznych CSV-ek (nie live results/), żeby test był hermetyczny i szybki.
Sprawdza, że generowany jest dokładnie zestaw 8 wykresów do raportu, oraz że
filtrowanie one-factor-at-a-time (OFAT) zawęża dane do właściwych eksperymentów.
"""
from pathlib import Path

import pandas as pd
import pytest

from plots.generate_plots import (
    GENERATIONS_OFAT_GROUP,
    MONTHLY_SCENARIO_NAME,
    MUTATION_OFAT_GROUP,
    POPULATION_OFAT_GROUP,
    generate_all_plots,
    load_dag_runs,
    load_results,
)

DEFAULT_SCENARIO_NAME = "scenariusz_domyslny_6p_7d_2z"

# Eksperymenty miesięczne: (id, populacja, generacje, mutacja).
MONTHLY_EXPERIMENTS = [
    ("mon01_bazowy", 60, 60, 0.10),
    ("mon02_populacja_30", 30, 60, 0.10),
    ("mon03_populacja_100", 100, 60, 0.10),
    ("mon04_populacja_150", 150, 60, 0.10),
    ("mon05_generacje_30", 60, 30, 0.10),
    ("mon06_generacje_100", 60, 100, 0.10),
    ("mon07_mutacja_005", 60, 60, 0.05),
    ("mon08_mutacja_020", 60, 60, 0.20),
    ("mon09_mutacja_030", 60, 60, 0.30),
]

EXPECTED_PLOTS = {
    "dag_duration_native_vs_rest.png",
    f"duration_native_vs_rest__{MONTHLY_SCENARIO_NAME}.png",
    f"total_penalty_native_vs_rest__{MONTHLY_SCENARIO_NAME}.png",
    f"population_size_impact__{MONTHLY_SCENARIO_NAME}.png",
    f"generations_impact__{MONTHLY_SCENARIO_NAME}.png",
    f"rest_overhead__{MONTHLY_SCENARIO_NAME}.png",
    f"mutation_rate_impact__{MONTHLY_SCENARIO_NAME}.png",
    "scenario_quick_vs_monthly.png",
}


def _experiment_row(implementation, experiment_id, scenario, pop, gen, mut, penalty, duration):
    return {
        "implementacja": implementation,
        "identyfikator_eksperymentu": experiment_id,
        "nazwa_scenariusza": scenario,
        "rozmiar_populacji": pop,
        "liczba_generacji": gen,
        "wspolczynnik_mutacji": mut,
        "wspolczynnik_krzyzowania": 0.7,
        "ziarno_losowe": 42,
        "najlepsza_generacja": 5,
        "czas_wykonania_sekundy": duration,
        "status": "sukces",
        "komunikat_bledu": "",
        "znacznik_czasu": "2026-01-01T00:00:00+00:00",
        "kara_calkowita": penalty,
        "kara_ograniczen_twardych": 0.0,
        "kara_ograniczen_miekkich": penalty,
        "kara_sprawiedliwosci": penalty,
        "liczba_naruszen_twardych": 0,
        "liczba_naruszen_miekkich": 0,
        "liczba_nieobsadzonych_zmian": 0,
        "liczba_przypisan_niedostepnych_pracownikow": 0,
        "liczba_przekroczen_limitu_dziennego": 0,
        "liczba_przekroczen_limitu_miesiecznego": 0,
    }


def _write_results(results_dir: Path) -> None:
    native_rows, rest_rows = [], []
    # Scenariusz miesięczny — wszystkie eksperymenty OFAT.
    for experiment_id, pop, gen, mut in MONTHLY_EXPERIMENTS:
        native_rows.append(_experiment_row("natywna", experiment_id, MONTHLY_SCENARIO_NAME,
                                            pop, gen, mut, penalty=pop / 10.0, duration=1.0))
        rest_rows.append(_experiment_row("REST", experiment_id, MONTHLY_SCENARIO_NAME,
                                         pop, gen, mut, penalty=pop / 10.0, duration=2.0))
    # Scenariusz domyślny — kilka eksperymentów (do scenario_quick_vs_monthly).
    for experiment_id in ("eks01_bazowy", "eks02_wieksza_populacja"):
        native_rows.append(_experiment_row("natywna", experiment_id, DEFAULT_SCENARIO_NAME,
                                            30, 40, 0.1, penalty=0.5, duration=0.1))
        rest_rows.append(_experiment_row("REST", experiment_id, DEFAULT_SCENARIO_NAME,
                                         30, 40, 0.1, penalty=0.5, duration=0.2))
    pd.DataFrame(native_rows).to_csv(results_dir / "native_results.csv", index=False)
    pd.DataFrame(rest_rows).to_csv(results_dir / "rest_results.csv", index=False)


def _write_dag_runs(results_dir: Path) -> None:
    pd.DataFrame([
        {"identyfikator_uruchomienia": "rn_quick", "dag_id": "native_employee_scheduling_dag",
         "implementacja": "natywna", "plik_eksperymentow": "experiments.json",
         "plik_scenariusza": "default_scenario.json", "liczba_eksperymentow": 6,
         "czas_calego_daga_sekundy": 3.0, "liczba_sukcesow": 6, "liczba_bledow": 0},
        {"identyfikator_uruchomienia": "rs_quick", "dag_id": "rest_employee_scheduling_dag",
         "implementacja": "REST", "plik_eksperymentow": "experiments.json",
         "plik_scenariusza": "default_scenario.json", "liczba_eksperymentow": 6,
         "czas_calego_daga_sekundy": 4.0, "liczba_sukcesow": 6, "liczba_bledow": 0},
        {"identyfikator_uruchomienia": "rn_monthly", "dag_id": "native_employee_scheduling_dag",
         "implementacja": "natywna", "plik_eksperymentow": "experiments_monthly.json",
         "plik_scenariusza": "monthly_scenario.json", "liczba_eksperymentow": 14,
         "czas_calego_daga_sekundy": 15.0, "liczba_sukcesow": 14, "liczba_bledow": 0},
        {"identyfikator_uruchomienia": "rs_monthly", "dag_id": "rest_employee_scheduling_dag",
         "implementacja": "REST", "plik_eksperymentow": "experiments_monthly.json",
         "plik_scenariusza": "monthly_scenario.json", "liczba_eksperymentow": 14,
         "czas_calego_daga_sekundy": 35.0, "liczba_sukcesow": 14, "liczba_bledow": 0},
    ]).to_csv(results_dir / "dag_runs.csv", index=False)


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


def test_generate_all_plots_produces_exactly_the_report_set(tmp_path: Path):
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    output_dir = tmp_path / "plots"

    _write_results(results_dir)
    _write_dag_runs(results_dir)

    written = generate_all_plots(results_dir, output_dir)
    names = {path.name for path in written}

    assert names == EXPECTED_PLOTS
    for path in written:
        assert path.exists() and path.stat().st_size > 0

    # Żaden wykres dla scenariusza domyślnego ani usunięte wykresy nie powstają.
    all_pngs = {p.name for p in output_dir.glob("*.png")}
    assert all_pngs == EXPECTED_PLOTS
    assert not any("domyslny" in name for name in all_pngs)
    assert "monthly_avg_experiment_time.png" not in all_pngs
    assert "dag_duration_vs_experiment_count.png" not in all_pngs


def test_ofat_groups_are_disjoint_by_purpose():
    """Baseline jest wspólny, ale każda grupa zmienia tylko swój parametr."""
    assert "mon01_bazowy" in POPULATION_OFAT_GROUP
    assert "mon01_bazowy" in GENERATIONS_OFAT_GROUP
    assert "mon01_bazowy" in MUTATION_OFAT_GROUP
    # Eksperyment generacyjny nie wpada do grupy populacji ani mutacji.
    assert "mon05_generacje_30" not in POPULATION_OFAT_GROUP
    assert "mon05_generacje_30" not in MUTATION_OFAT_GROUP
    # Eksperyment mutacyjny nie wpada do grupy populacji ani generacji.
    assert "mon08_mutacja_020" not in POPULATION_OFAT_GROUP
    assert "mon08_mutacja_020" not in GENERATIONS_OFAT_GROUP
