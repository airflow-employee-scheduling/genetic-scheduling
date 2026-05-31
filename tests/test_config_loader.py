"""Testy dla app.config_loader: wczytywanie JSON do obiektow domeny."""
import json
from pathlib import Path

import pytest

from app.config_loader import load_experiments, load_scenario
from app.models import ExperimentBatch, ExperimentConfig


def _repo_configs_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "configs"


def test_load_experiments_returns_batch_for_default_file():
    batch = load_experiments(_repo_configs_dir() / "experiments.json")
    assert isinstance(batch, ExperimentBatch)
    assert batch.scenario_file == "default_scenario.json"
    assert len(batch.experiments) == 6
    for experiment in batch.experiments:
        assert isinstance(experiment, ExperimentConfig)
        assert experiment.experiment_id  # niepusty
        assert experiment.population_size > 0


def test_load_experiments_leaves_scenario_name_empty_for_caller_to_fill():
    """Plik JSON nie zawiera scenario_name; wypełnia je caller na podstawie
    załadowanego Scenario (żeby CSV pokazywał scenario.name, nie nazwę pliku)."""
    batch = load_experiments(_repo_configs_dir() / "experiments.json")
    assert all(experiment.scenario_name == "" for experiment in batch.experiments)


def test_load_experiments_rejects_missing_keys(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"experiments": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="scenario_file"):
        load_experiments(path)


def test_load_scenario_handles_all_keyword_for_availability():
    scenario = load_scenario(_repo_configs_dir() / "default_scenario.json")
    all_slots = {(d, s) for d in scenario.days for s in scenario.shifts}
    fully_available = [e for e in scenario.employees if e.available_slots == all_slots]
    # P1-P4 (Jan, Anna, Piotr, Katarzyna) mają pełną dostępność.
    assert len(fully_available) == 4


def test_monthly_scenario_loads_with_per_shift_required_staff():
    scenario = load_scenario(_repo_configs_dir() / "monthly_scenario.json")
    assert scenario.name == "scenariusz_miesieczny_20p_30d_3z"
    assert len(scenario.employees) == 20
    assert len(scenario.days) == 30
    assert scenario.shifts == ["rano", "popoludnie", "noc"]
    # Per-shift required staff override z scenariusza.
    assert scenario.required_staff_for("rano") == 4
    assert scenario.required_staff_for("popoludnie") == 4
    assert scenario.required_staff_for("noc") == 2
    # Fallback dla nieznanej zmiany.
    assert scenario.required_staff_for("nieznana") == scenario.required_staff


def test_load_experiments_monthly():
    batch = load_experiments(_repo_configs_dir() / "experiments_monthly.json")
    assert batch.scenario_file == "monthly_scenario.json"
    assert len(batch.experiments) == 14
    # Wszystkie ID zaczynają się od "mon".
    assert all(e.experiment_id.startswith("mon") for e in batch.experiments)
