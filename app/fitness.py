"""Funkcja kosztu grafiku: skladniki kar twardych i miekkich.

Zwraca FitnessResult, dzieki czemu wywolujacy moze sortowac osobniki po
total_penalty oraz zapisac pelne rozbicie kar do CSV. Czym mniejsza wartosc tym lepiej,
0 oznacza grafik idealny.
"""
from math import sqrt

from app.models import FitnessResult, Schedule, Scenario

# Domyslne wagi skladnikow kary. Ograniczenia twarde maja wage 100, a miekkie 1,
# bo naruszenie twarde (np. niedostepny pracownik na zmianie) czyni grafik
# nieakceptowalnym, podczas gdy naruszenie miekkie tylko obniza jego jakosc.
# Dzieki temu algorytm najpierw eliminuje naruszenia twarde, a dopiero potem
# optymalizuje skladniki miekkie.
DEFAULT_WEIGHTS: dict[str, float] = {
    "understaffed": 100.0,
    "unavailable": 100.0,
    "daily_limit": 100.0,
    "fairness": 1.0,
    "max_shifts": 1.0,
    "preference": 1.0,
}


def compute_penalty(schedule: Schedule, scenario: Scenario) -> FitnessResult:
    """Oblicza kare grafiku jako sume wazonych skladnikow.

    Liczone skladniki:
    - niedoobsadzenie zmian (twarde): brakujace osoby wzgledem wymaganej obsady,
    - przypisania niedostepnych pracownikow (twarde): osoba na slocie, w ktorym
      nie jest dostepna,
    - przekroczenia limitu dziennego (twarde): pracownik na wiecej niz jednej
      zmianie w tym samym dniu ponad max_shifts_per_day,
    - sprawiedliwosc (miekka): odchylenie standardowe liczby zmian na pracownika,
    - przekroczenia limitu miesiecznego (miekkie): wiecej zmian niz indywidualny
      max_shifts danego pracownika,
    - nietrafione preferencje (miekkie): przypisanie poza zadeklarowanymi
      preferencjami pracownika.

    Wagi pochodza z DEFAULT_WEIGHTS i moga byc nadpisane przez scenario.weights.
    """
    weights = {**DEFAULT_WEIGHTS, **(scenario.weights or {})}
    employees_by_id = {e.id: e for e in scenario.employees}

    understaffed_count = 0
    unavailable_count = 0
    shifts_per_employee: dict[str, int] = {e.id: 0 for e in scenario.employees}
    shifts_per_employee_day: dict[tuple[str, str], int] = {}

    # Jedno przejscie po slotach: zlicza niedoobsadzenie, niedostepnosc oraz
    # buduje statystyki liczby zmian na pracownika i na pracownika w danym dniu.
    for (day, shift), assigned_employees in schedule.items():
        required = scenario.required_staff_for(shift)
        if len(assigned_employees) < required:
            understaffed_count += required - len(assigned_employees)
        for employee_id in assigned_employees:
            employee = employees_by_id.get(employee_id)
            if employee is not None and (day, shift) not in employee.available_slots:
                unavailable_count += 1
            shifts_per_employee[employee_id] = shifts_per_employee.get(employee_id, 0) + 1
            key = (employee_id, day)
            shifts_per_employee_day[key] = shifts_per_employee_day.get(key, 0) + 1

    # Naruszenia limitu dziennego: kazda zmiana ponad max_shifts_per_day w jednym
    # dniu liczy sie jako jedno naruszenie.
    daily_limit_overshoot = 0
    for count in shifts_per_employee_day.values():
        if count > scenario.max_shifts_per_day:
            daily_limit_overshoot += count - scenario.max_shifts_per_day

    # Sprawiedliwosc: odchylenie standardowe liczby zmian na pracownika.
    # Im rownomierniej rozlozona praca, tym mniejsza wartosc.
    counts = list(shifts_per_employee.values())
    if counts:
        mean = sum(counts) / len(counts)
        variance = sum((c - mean) ** 2 for c in counts) / len(counts)
        fairness_stddev = sqrt(variance)
    else:
        fairness_stddev = 0.0

    # Przekroczenia indywidualnego limitu miesiecznego (jesli pracownik ma
    # ustawione max_shifts).
    max_shifts_overshoot = 0
    for employee in scenario.employees:
        if employee.max_shifts is not None:
            overshoot = shifts_per_employee.get(employee.id, 0) - employee.max_shifts
            if overshoot > 0:
                max_shifts_overshoot += overshoot

    # Nietrafione preferencje: przypisanie pracownika poza jego preferencjami.
    # Liczone tylko dla pracownikow, ktorzy w ogole zadeklarowali preferencje.
    preference_misses = 0
    for employee in scenario.employees:
        if not employee.preferences:
            continue
        for (day, shift), assigned_employees in schedule.items():
            if employee.id in assigned_employees and (day, shift) not in employee.preferences:
                preference_misses += 1

    # Skladniki *_penalty to liczniki przemnozone przez wagi, a *_count to
    # surowe liczniki naruszen (do raportowania ich liczby niezaleznie od wag).
    return FitnessResult(
        understaffed_shift_penalty=understaffed_count * weights["understaffed"],
        unavailable_employee_penalty=unavailable_count * weights["unavailable"],
        daily_limit_penalty=daily_limit_overshoot * weights["daily_limit"],
        fairness_penalty=fairness_stddev * weights["fairness"],
        max_shifts_penalty=max_shifts_overshoot * weights["max_shifts"],
        preference_penalty=preference_misses * weights["preference"],
        understaffed_shift_count=understaffed_count,
        unavailable_employee_count=unavailable_count,
        daily_limit_count=daily_limit_overshoot,
        max_shifts_count=max_shifts_overshoot,
        preference_miss_count=preference_misses,
    )
