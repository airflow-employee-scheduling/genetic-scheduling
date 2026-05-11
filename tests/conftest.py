"""Wspólne fixtures i helpery dla testów."""
from app.models import Employee, ExperimentConfig, Scenario

# Polskie nazwy dni i zmian (ASCII — bezpieczne klucze techniczne).
SIMPLE_DAYS = ["poniedzialek", "wtorek"]
SIMPLE_SHIFTS = ["rano", "popoludnie"]


def make_simple_scenario(weights: dict | None = None) -> Scenario:
    """Scenariusz 4 pracowników × 2 dni × 2 zmiany, wszyscy pracownicy dostępni
    wszędzie — baseline do testów funkcji kosztu."""
    all_slots = {(d, s) for d in SIMPLE_DAYS for s in SIMPLE_SHIFTS}
    polish_names = ["Jan", "Anna", "Piotr", "Katarzyna"]
    employees = [
        Employee(id=f"P{i + 1}", name=polish_names[i], available_slots=set(all_slots))
        for i in range(4)
    ]
    return Scenario(
        name="testowy_prosty",
        days=list(SIMPLE_DAYS),
        shifts=list(SIMPLE_SHIFTS),
        required_staff=2,
        max_shifts_per_day=1,
        employees=employees,
        weights=weights or {
            "understaffed": 100, "unavailable": 100, "daily_limit": 100,
            "fairness": 0, "max_shifts": 0, "preference": 0,
        },
    )


def make_default_ga_config(seed: int = 42) -> ExperimentConfig:
    return ExperimentConfig(
        experiment_id="test-domyslny",
        scenario_name="testowy_prosty",
        population_size=10,
        generations=5,
        mutation_rate=0.1,
        crossover_rate=0.7,
        tournament_size=3,
        elitism_count=1,
        seed=seed,
    )
