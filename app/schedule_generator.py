"""Inicjalizacja losowa i operatory algorytmu genetycznego na grafikach."""
import random

from app.models import Schedule, Scenario


def random_schedule(scenario: Scenario, rng: random.Random) -> Schedule:
    """Tworzy losowy grafik.

    Kazdy slot dostaje required_staff_for(shift) roznych pracownikow
    wylosowanych jednostajnie. Liczba obsady moze byc rozna dla roznych zmian.
    """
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
    """Mutacja per slot.

    Dla kazdego slotu z prawdopodobienstwem mutation_rate podmienia jednego
    przypisanego pracownika na innego, nieobecnego jeszcze na tym slocie.
    Zwraca nowy grafik, nie modyfikuje wejsciowego.
    """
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
    """Krzyzowanie jednopunktowe po uporzadkowanej liscie slotow.

    Sloty przed wylosowanym punktem pochodza od parent_a, a od punktu wlacznie
    od parent_b. Zwraca nowy grafik bedacy dzieckiem obu rodzicow.
    """
    slots = scenario.slots
    if len(slots) < 2:
        return {k: list(v) for k, v in parent_a.items()}
    point = rng.randrange(1, len(slots))
    child: Schedule = {}
    for i, slot in enumerate(slots):
        src = parent_a if i < point else parent_b
        child[slot] = list(src.get(slot, []))
    return child
