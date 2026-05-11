"""Single-experiment wrapper: runs the GA, times it, returns ExperimentResult."""
import time
from datetime import datetime, timezone
from typing import Any

from app.genetic_algorithm import run_ga
from app.models import ExperimentConfig, ExperimentResult, Scenario


def _common_fields(
    config: ExperimentConfig,
    scenario: Scenario,
    implementation: str,
    timestamp: str,
    duration_seconds: float,
) -> dict[str, Any]:
    return {
        "implementation": implementation,
        "experiment_id": config.experiment_id,
        "scenario_name": scenario.name,
        "population_size": config.population_size,
        "generations": config.generations,
        "mutation_rate": config.mutation_rate,
        "crossover_rate": config.crossover_rate,
        "seed": config.seed,
        "duration_seconds": duration_seconds,
        "timestamp": timestamp,
    }


def _success_result(
    common_fields: dict[str, Any],
    ga_result: dict[str, Any],
) -> ExperimentResult:
    return ExperimentResult(
        **common_fields,
        best_generation=ga_result["best_generation"],
        status="sukces",
        error_message="",
        fitness=ga_result["best_fitness"],
        best_schedule=ga_result["best_schedule"],
        history=ga_result["history"],
    )


def _error_result(
    common_fields: dict[str, Any],
    error: Exception,
) -> ExperimentResult:
    return ExperimentResult(
        **common_fields,
        best_generation=-1,
        status="blad",
        # Zachowujemy typ wyjątku — sam komunikat (np. dla KeyError("foo"))
        # gubiłby informację, że to KeyError.
        error_message=f"{type(error).__name__}: {error}",
        fitness=None,
        best_schedule=None,
        history=[],
    )


def run_experiment(
    config: ExperimentConfig,
    scenario: Scenario,
    implementation: str = "natywna",
) -> ExperimentResult:
    timestamp = datetime.now(timezone.utc).isoformat()
    start = time.perf_counter()
    try:
        ga_result = run_ga(scenario, config)
        duration = time.perf_counter() - start
        return _success_result(
            _common_fields(config, scenario, implementation, timestamp, duration),
            ga_result,
        )
    except Exception as error:
        duration = time.perf_counter() - start
        return _error_result(
            _common_fields(config, scenario, implementation, timestamp, duration),
            error,
        )
