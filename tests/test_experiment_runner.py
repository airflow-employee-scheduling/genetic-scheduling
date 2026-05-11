from pathlib import Path

from app.config_loader import load_scenario
from app.experiment_runner import run_experiment
from app.models import ExperimentConfig, ExperimentResult, FitnessResult

# Polskie nazwy kolumn — patrz app/results_writer.py::CSV_FIELDNAMES.
REQUIRED_CSV_FIELDS = [
    "implementacja",
    "identyfikator_eksperymentu",
    "nazwa_scenariusza",
    "rozmiar_populacji",
    "liczba_generacji",
    "wspolczynnik_mutacji",
    "wspolczynnik_krzyzowania",
    "ziarno_losowe",
    "kara_calkowita",
    "kara_ograniczen_twardych",
    "kara_ograniczen_miekkich",
    "kara_sprawiedliwosci",
    "liczba_naruszen_twardych",
    "liczba_naruszen_miekkich",
    "liczba_nieobsadzonych_zmian",
    "liczba_przypisan_niedostepnych_pracownikow",
    "liczba_przekroczen_limitu_dziennego",
    "liczba_przekroczen_limitu_miesiecznego",
    "najlepsza_generacja",
    "czas_wykonania_sekundy",
    "status",
    "komunikat_bledu",
    "znacznik_czasu",
]


def _default_scenario_path() -> Path:
    return Path(__file__).resolve().parents[1] / "configs" / "default_scenario.json"


def _default_experiment_config(scenario_name: str) -> ExperimentConfig:
    return ExperimentConfig(
        experiment_id="run-1",
        scenario_name=scenario_name,
        population_size=8,
        generations=4,
        mutation_rate=0.1,
        crossover_rate=0.7,
        tournament_size=3,
        elitism_count=1,
        seed=7,
    )


def test_default_scenario_loads():
    scenario = load_scenario(_default_scenario_path())
    assert scenario.name == "scenariusz_domyslny_6p_7d_2z"
    assert len(scenario.employees) == 6
    assert len(scenario.days) == 7
    assert scenario.shifts == ["rano", "popoludnie"]


def test_run_experiment_returns_experiment_result():
    scenario = load_scenario(_default_scenario_path())
    result = run_experiment(
        _default_experiment_config(scenario.name), scenario, implementation="natywna"
    )
    assert isinstance(result, ExperimentResult)
    assert result.status == "sukces"
    assert result.implementation == "natywna"
    assert isinstance(result.fitness, FitnessResult)
    assert result.duration_seconds >= 0
    assert result.best_schedule is not None


def test_to_csv_row_contains_all_required_fields():
    scenario = load_scenario(_default_scenario_path())
    result = run_experiment(_default_experiment_config(scenario.name), scenario)
    row = result.to_csv_row()
    for field_name in REQUIRED_CSV_FIELDS:
        assert field_name in row, f"brakuje kolumny CSV: {field_name}"


def test_best_schedule_as_json_dict_uses_pipe_delimited_keys():
    scenario = load_scenario(_default_scenario_path())
    result = run_experiment(_default_experiment_config(scenario.name), scenario)
    serialized = result.best_schedule_as_json_dict()
    assert serialized is not None
    expected_key_count = len(scenario.days) * len(scenario.shifts)
    assert len(serialized) == expected_key_count
    for key in serialized:
        assert "|" in key  # forma "dzien|zmiana"
