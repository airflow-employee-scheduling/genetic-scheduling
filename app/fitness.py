"""Schedule cost function — hard and soft penalty components.

Returns a ``FitnessResult`` so callers can rank by ``total_penalty`` and log
the full breakdown to CSV. Lower is better; 0 means a perfect schedule.
"""
from math import sqrt

from app.models import FitnessResult, Schedule, Scenario

DEFAULT_WEIGHTS: dict[str, float] = {
    "understaffed": 100.0,
    "unavailable": 100.0,
    "daily_limit": 100.0,
    "fairness": 1.0,
    "max_shifts": 1.0,
    "preference": 1.0,
}


def compute_penalty(schedule: Schedule, scenario: Scenario) -> FitnessResult:
    weights = {**DEFAULT_WEIGHTS, **(scenario.weights or {})}
    employees_by_id = {e.id: e for e in scenario.employees}

    understaffed_count = 0
    unavailable_count = 0
    shifts_per_employee: dict[str, int] = {e.id: 0 for e in scenario.employees}
    shifts_per_employee_day: dict[tuple[str, str], int] = {}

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

    daily_limit_overshoot = 0
    for count in shifts_per_employee_day.values():
        if count > scenario.max_shifts_per_day:
            daily_limit_overshoot += count - scenario.max_shifts_per_day

    counts = list(shifts_per_employee.values())
    if counts:
        mean = sum(counts) / len(counts)
        variance = sum((c - mean) ** 2 for c in counts) / len(counts)
        fairness_stddev = sqrt(variance)
    else:
        fairness_stddev = 0.0

    max_shifts_overshoot = 0
    for employee in scenario.employees:
        if employee.max_shifts is not None:
            overshoot = shifts_per_employee.get(employee.id, 0) - employee.max_shifts
            if overshoot > 0:
                max_shifts_overshoot += overshoot

    preference_misses = 0
    for employee in scenario.employees:
        if not employee.preferences:
            continue
        for (day, shift), assigned_employees in schedule.items():
            if employee.id in assigned_employees and (day, shift) not in employee.preferences:
                preference_misses += 1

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
