from app.genetic_algorithm import run_ga
from app.models import FitnessResult

from tests.conftest import make_default_ga_config, make_simple_scenario


def test_ga_returns_required_fields():
    scenario = make_simple_scenario()
    config = make_default_ga_config()
    result = run_ga(scenario, config)
    for key in ("best_schedule", "best_fitness", "best_generation", "history"):
        assert key in result
    assert isinstance(result["best_fitness"], FitnessResult)
    assert result["best_fitness"].total_penalty >= 0


def test_ga_history_is_non_increasing():
    scenario = make_simple_scenario()
    config = make_default_ga_config()
    history = run_ga(scenario, config)["history"]
    for i in range(1, len(history)):
        assert history[i] <= history[i - 1] + 1e-9


def test_ga_is_reproducible_under_same_seed():
    scenario = make_simple_scenario()
    config = make_default_ga_config(seed=123)
    first_run = run_ga(scenario, config)
    second_run = run_ga(scenario, config)
    assert first_run["best_fitness"].total_penalty == second_run["best_fitness"].total_penalty
    assert first_run["history"] == second_run["history"]


def test_ga_history_length_matches_generations_plus_one():
    scenario = make_simple_scenario()
    config = make_default_ga_config()
    result = run_ga(scenario, config)
    assert len(result["history"]) == config.generations + 1
