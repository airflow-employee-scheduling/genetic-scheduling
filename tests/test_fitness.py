from app.fitness import compute_penalty

from tests.conftest import make_simple_scenario


def test_perfect_schedule_has_zero_total_penalty():
    scenario = make_simple_scenario()
    schedule = {
        ("poniedzialek", "rano"): ["P1", "P2"],
        ("poniedzialek", "popoludnie"): ["P3", "P4"],
        ("wtorek", "rano"): ["P1", "P2"],
        ("wtorek", "popoludnie"): ["P3", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    assert fitness.hard_constraint_penalty == 0
    assert fitness.total_penalty == 0


def test_understaffed_shift_counts():
    scenario = make_simple_scenario()
    schedule = {
        ("poniedzialek", "rano"): ["P1"],  # brak 1 osoby
        ("poniedzialek", "popoludnie"): ["P3", "P4"],
        ("wtorek", "rano"): ["P1", "P2"],
        ("wtorek", "popoludnie"): ["P3", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    assert fitness.understaffed_shift_penalty == 100
    assert fitness.hard_constraint_penalty >= 100


def test_unavailable_employee_counted():
    scenario = make_simple_scenario()
    scenario.employees[0].available_slots.discard(("poniedzialek", "rano"))
    schedule = {
        ("poniedzialek", "rano"): ["P1", "P2"],  # P1 nie jest dostępny
        ("poniedzialek", "popoludnie"): ["P3", "P4"],
        ("wtorek", "rano"): ["P1", "P2"],
        ("wtorek", "popoludnie"): ["P3", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    assert fitness.unavailable_employee_penalty == 100


def test_daily_limit_counted():
    scenario = make_simple_scenario()
    schedule = {
        ("poniedzialek", "rano"): ["P1", "P2"],
        ("poniedzialek", "popoludnie"): ["P1", "P3"],  # P1 dwa razy w poniedzialek (limit 1)
        ("wtorek", "rano"): ["P1", "P2"],
        ("wtorek", "popoludnie"): ["P3", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    assert fitness.daily_limit_penalty == 100  # dokładnie jedno naruszenie × waga 100


def test_fairness_penalty_active_when_weighted():
    scenario = make_simple_scenario(weights={
        "understaffed": 100, "unavailable": 100, "daily_limit": 100,
        "fairness": 10, "max_shifts": 0, "preference": 0,
    })
    # P1 dostaje całą pracę
    schedule = {
        ("poniedzialek", "rano"): ["P1", "P2"],
        ("poniedzialek", "popoludnie"): ["P1", "P3"],
        ("wtorek", "rano"): ["P1", "P2"],
        ("wtorek", "popoludnie"): ["P1", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    assert fitness.fairness_penalty > 0


def test_result_exposes_total_penalty_not_best_penalty():
    """Regresja: wynik musi wystawiać ``total_penalty`` (nie ``best_penalty``)."""
    scenario = make_simple_scenario()
    schedule = {(day, shift): ["P1", "P2"] for day in scenario.days for shift in scenario.shifts}
    fitness = compute_penalty(schedule, scenario)
    assert hasattr(fitness, "total_penalty")
    assert not hasattr(fitness, "best_penalty")


def test_fitness_result_exposes_raw_violation_counts():
    """Surowe liczniki muszą zgadzać się z karami (kara = licznik × waga)."""
    scenario = make_simple_scenario()
    scenario.employees[0].available_slots.discard(("poniedzialek", "rano"))
    schedule = {
        ("poniedzialek", "rano"): ["P1"],  # 1 brak + P1 niedostępny → 1 understaffed + 1 unavailable
        ("poniedzialek", "popoludnie"): ["P1", "P3"],  # P1 drugi raz w pn → 1 daily_limit
        ("wtorek", "rano"): ["P1", "P2"],
        ("wtorek", "popoludnie"): ["P3", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    assert fitness.understaffed_shift_count == 1
    assert fitness.unavailable_employee_count == 1
    assert fitness.daily_limit_count == 1
    assert fitness.hard_violation_count == 3
    # Waga "understaffed" = 100; licznik 1 → kara 100. Sprawdzamy spójność.
    assert fitness.understaffed_shift_penalty == 100
    assert fitness.daily_limit_penalty == 100


def test_understaffed_uses_per_shift_required_staff_when_set():
    """Per-shift override: rano wymaga 3 osób, popoludnie zostaje przy 2."""
    scenario = make_simple_scenario()
    scenario.required_staff_per_shift = {"rano": 3}  # override tylko dla rano
    schedule = {
        # rano niedoobsadzone o 1 każdego dnia (2 z 3) → 2 sloty × 1 = 2
        ("poniedzialek", "rano"): ["P1", "P2"],
        ("poniedzialek", "popoludnie"): ["P3", "P4"],
        ("wtorek", "rano"): ["P1", "P2"],
        ("wtorek", "popoludnie"): ["P3", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    # waga "understaffed" = 100; 2 brakujące osoby → 200
    assert fitness.understaffed_shift_penalty == 200


def test_total_penalty_equals_hard_plus_soft():
    scenario = make_simple_scenario(weights={
        "understaffed": 100, "unavailable": 100, "daily_limit": 100,
        "fairness": 5, "max_shifts": 0, "preference": 0,
    })
    schedule = {
        ("poniedzialek", "rano"): ["P1", "P2"],
        ("poniedzialek", "popoludnie"): ["P1", "P3"],
        ("wtorek", "rano"): ["P2", "P4"],
        ("wtorek", "popoludnie"): ["P3", "P4"],
    }
    fitness = compute_penalty(schedule, scenario)
    assert fitness.total_penalty == (
        fitness.hard_constraint_penalty + fitness.soft_constraint_penalty
    )
