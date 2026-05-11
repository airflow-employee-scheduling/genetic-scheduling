"""Domain models: Employee, Scenario, ExperimentConfig, FitnessResult, ExperimentResult.

Schedule is represented in memory as ``dict[tuple[str, str], list[str]]`` —
mapping ``(day, shift)`` to a list of assigned employee IDs. This is not a
class — it is a plain dict for cheap copy/mutate during the GA.
"""
from dataclasses import dataclass, field
from typing import Any, Optional

Slot = tuple[str, str]  # (day, shift_name)
Schedule = dict[Slot, list[str]]


@dataclass
class Employee:
    id: str
    name: str
    available_slots: set[Slot] = field(default_factory=set)
    max_shifts: Optional[int] = None
    preferences: set[Slot] = field(default_factory=set)


@dataclass
class Scenario:
    name: str
    days: list[str]
    shifts: list[str]
    required_staff: int
    max_shifts_per_day: int
    employees: list[Employee]
    weights: dict[str, float] = field(default_factory=dict)
    # Per-shift override liczby wymaganych pracowników. Klucz: nazwa zmiany.
    # Brak klucza ⇒ użyj wartości ``required_staff`` (globalny fallback).
    required_staff_per_shift: dict[str, int] = field(default_factory=dict)

    @property
    def slots(self) -> list[Slot]:
        return [(d, s) for d in self.days for s in self.shifts]

    def required_staff_for(self, shift: str) -> int:
        """Liczba pracowników wymaganych na zmianie ``shift``. Najpierw zagląda
        do ``required_staff_per_shift``, a w razie braku — zwraca globalny fallback."""
        return self.required_staff_per_shift.get(shift, self.required_staff)


@dataclass
class ExperimentConfig:
    experiment_id: str
    scenario_name: str
    population_size: int
    generations: int
    mutation_rate: float
    crossover_rate: float
    tournament_size: int
    elitism_count: int
    seed: int


@dataclass
class ExperimentBatch:
    """A batch of experiments sharing one scenario file.

    Produced by ``app.config_loader.load_experiments``. The DAGs use this to
    fan out one mapped task per experiment, all reading the same scenario
    from disk.
    """
    scenario_file: str
    experiments: list[ExperimentConfig]


@dataclass
class FitnessResult:
    """Breakdown of a single schedule's cost. Lower is better; 0 is perfect.

    Pola ``*_penalty`` to ważone kary (wartość × waga), pola ``*_count`` to
    surowe liczniki naruszeń przed pomnożeniem przez wagę. Hard, soft i total
    są wyliczane — jedno źródło prawdy per komponent.
    """
    understaffed_shift_penalty: float
    unavailable_employee_penalty: float
    daily_limit_penalty: float
    fairness_penalty: float
    max_shifts_penalty: float
    preference_penalty: float
    # Surowe liczniki naruszeń — defaultem 0 dla starych call-site'ów.
    understaffed_shift_count: int = 0
    unavailable_employee_count: int = 0
    daily_limit_count: int = 0
    max_shifts_count: int = 0
    preference_miss_count: int = 0

    @property
    def hard_constraint_penalty(self) -> float:
        return (
            self.understaffed_shift_penalty
            + self.unavailable_employee_penalty
            + self.daily_limit_penalty
        )

    @property
    def soft_constraint_penalty(self) -> float:
        return (
            self.fairness_penalty
            + self.max_shifts_penalty
            + self.preference_penalty
        )

    @property
    def total_penalty(self) -> float:
        return self.hard_constraint_penalty + self.soft_constraint_penalty

    @property
    def hard_violation_count(self) -> int:
        """Łączna liczba naruszeń twardych (suma surowych liczników)."""
        return (
            self.understaffed_shift_count
            + self.unavailable_employee_count
            + self.daily_limit_count
        )

    @property
    def soft_violation_count(self) -> int:
        """Łączna liczba naruszeń miękkich (przekroczenia limitu miesięcznego +
        nietrafione preferencje). ``fairness`` jest ciągłym odchyleniem
        standardowym, nie liczbą naruszeń — nie wlicza się tu."""
        return self.max_shifts_count + self.preference_miss_count


@dataclass
class ExperimentResult:
    """Outcome of one experiment run — in-memory representation of one CSV row.

    The ``fitness``, ``best_schedule`` and ``history`` fields are absent in the
    error path (``status == "error"``). Use ``to_csv_row()`` to flatten for CSV.
    """
    implementation: str
    experiment_id: str
    scenario_name: str
    population_size: int
    generations: int
    mutation_rate: float
    crossover_rate: float
    seed: int
    best_generation: int
    duration_seconds: float
    status: str
    error_message: str
    timestamp: str
    fitness: Optional[FitnessResult] = None
    best_schedule: Optional[Schedule] = None
    history: list[float] = field(default_factory=list)

    def to_csv_row(self) -> dict[str, Any]:
        """Płaski słownik zgodny ze schematem CSV (polskie nazwy kolumn).

        Dla wierszy z ``status == "blad"`` kolumny kar zawierają pusty string."""
        row: dict[str, Any] = {
            "implementacja": self.implementation,
            "identyfikator_eksperymentu": self.experiment_id,
            "nazwa_scenariusza": self.scenario_name,
            "rozmiar_populacji": self.population_size,
            "liczba_generacji": self.generations,
            "wspolczynnik_mutacji": self.mutation_rate,
            "wspolczynnik_krzyzowania": self.crossover_rate,
            "ziarno_losowe": self.seed,
            "najlepsza_generacja": self.best_generation,
            "czas_wykonania_sekundy": self.duration_seconds,
            "status": self.status,
            "komunikat_bledu": self.error_message,
            "znacznik_czasu": self.timestamp,
        }
        if self.fitness is not None:
            row["kara_calkowita"] = self.fitness.total_penalty
            row["kara_ograniczen_twardych"] = self.fitness.hard_constraint_penalty
            row["kara_ograniczen_miekkich"] = self.fitness.soft_constraint_penalty
            row["kara_sprawiedliwosci"] = self.fitness.fairness_penalty
            row["liczba_naruszen_twardych"] = self.fitness.hard_violation_count
            row["liczba_naruszen_miekkich"] = self.fitness.soft_violation_count
            row["liczba_nieobsadzonych_zmian"] = self.fitness.understaffed_shift_count
            row["liczba_przypisan_niedostepnych_pracownikow"] = self.fitness.unavailable_employee_count
            row["liczba_przekroczen_limitu_dziennego"] = self.fitness.daily_limit_count
            row["liczba_przekroczen_limitu_miesiecznego"] = self.fitness.max_shifts_count
        else:
            row["kara_calkowita"] = ""
            row["kara_ograniczen_twardych"] = ""
            row["kara_ograniczen_miekkich"] = ""
            row["kara_sprawiedliwosci"] = ""
            row["liczba_naruszen_twardych"] = ""
            row["liczba_naruszen_miekkich"] = ""
            row["liczba_nieobsadzonych_zmian"] = ""
            row["liczba_przypisan_niedostepnych_pracownikow"] = ""
            row["liczba_przekroczen_limitu_dziennego"] = ""
            row["liczba_przekroczen_limitu_miesiecznego"] = ""
        return row

    def best_schedule_as_json_dict(self) -> Optional[dict[str, list[str]]]:
        """Convert tuple-keyed schedule into ``"day|shift" -> [emp_ids]`` JSON shape."""
        if self.best_schedule is None:
            return None
        return {
            f"{day}|{shift}": list(emps)
            for (day, shift), emps in self.best_schedule.items()
        }
