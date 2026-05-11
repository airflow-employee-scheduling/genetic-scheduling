import random

from app.schedule_generator import crossover, mutate, random_schedule

from tests.conftest import make_simple_scenario


def test_random_schedule_covers_all_slots_with_required_staff():
    sc = make_simple_scenario()
    rng = random.Random(0)
    schedule = random_schedule(sc, rng)
    assert set(schedule.keys()) == set(sc.slots)
    for assigned in schedule.values():
        assert len(assigned) == sc.required_staff
        assert len(set(assigned)) == len(assigned)  # no duplicates per slot


def test_mutation_preserves_structure():
    sc = make_simple_scenario()
    rng = random.Random(0)
    schedule = random_schedule(sc, rng)
    mutated = mutate(schedule, sc, mutation_rate=1.0, rng=rng)
    assert set(mutated.keys()) == set(schedule.keys())
    for slot, assigned in mutated.items():
        assert len(assigned) == len(schedule[slot])
        assert len(set(assigned)) == len(assigned)


def test_random_schedule_respects_per_shift_required_staff():
    sc = make_simple_scenario()
    sc.required_staff_per_shift = {"rano": 3, "popoludnie": 1}
    rng = random.Random(0)
    schedule = random_schedule(sc, rng)
    for (day, shift), assigned in schedule.items():
        expected = sc.required_staff_for(shift)
        assert len(assigned) == expected, f"{(day, shift)} ma {len(assigned)}, oczekiwano {expected}"
        assert len(set(assigned)) == len(assigned)


def test_crossover_returns_full_schedule():
    sc = make_simple_scenario()
    rng = random.Random(0)
    a = random_schedule(sc, rng)
    b = random_schedule(sc, rng)
    child = crossover(a, b, sc, rng)
    assert set(child.keys()) == set(sc.slots)
    for slot in sc.slots:
        assert child[slot] == a[slot] or child[slot] == b[slot]
