"""Random initialization and GA operators on Schedule dicts."""
import random

from app.models import Schedule, Scenario


def random_schedule(scenario: Scenario, rng: random.Random) -> Schedule:
    """Każdy slot dostaje ``required_staff_for(shift)`` różnych pracowników
    wylosowanych jednostajnie. Liczba obsady może być różna per zmiana."""
    emp_ids = [e.id for e in scenario.employees]
    schedule: Schedule = {}
    for slot in scenario.slots:
        _, shift = slot
        required = scenario.required_staff_for(shift)
        k = min(required, len(emp_ids))
        schedule[slot] = rng.sample(emp_ids, k)
    return schedule


def mutate(
    schedule: Schedule,
    scenario: Scenario,
    mutation_rate: float,
    rng: random.Random,
) -> Schedule:
    """Per-slot mutation: with probability ``mutation_rate`` swap one assignment."""
    emp_ids = [e.id for e in scenario.employees]
    new: Schedule = {k: list(v) for k, v in schedule.items()}
    for slot, assigned in new.items():
        if not assigned:
            continue
        if rng.random() < mutation_rate:
            idx = rng.randrange(len(assigned))
            candidates = [e for e in emp_ids if e not in assigned]
            if candidates:
                assigned[idx] = rng.choice(candidates)
    return new


def crossover(
    parent_a: Schedule,
    parent_b: Schedule,
    scenario: Scenario,
    rng: random.Random,
) -> Schedule:
    """One-point crossover on the ordered list of slots."""
    slots = scenario.slots
    if len(slots) < 2:
        return {k: list(v) for k, v in parent_a.items()}
    point = rng.randrange(1, len(slots))
    child: Schedule = {}
    for i, slot in enumerate(slots):
        src = parent_a if i < point else parent_b
        child[slot] = list(src.get(slot, []))
    return child
