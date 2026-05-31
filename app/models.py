"""Modele domeny: Employee, Scenario, ExperimentConfig, FitnessResult, ExperimentResult.

Grafik (Schedule) jest reprezentowany w pamieci jako
``dict[tuple[str, str], list[str]]``, czyli mapowanie pary ``(dzien, zmiana)``
na liste identyfikatorow przypisanych pracownikow.
"""
from dataclasses import dataclass, field
from typing import Any, Optional

Slot = tuple[str, str]  # (dzien, nazwa_zmiany)
Schedule = dict[Slot, list[str]]


@dataclass
class Employee:
    """Pojedynczy pracownik: dostepnosc, opcjonalny limit zmian i preferencje."""
    id: str
    name: str
    available_slots: set[Slot] = field(default_factory=set)
    max_shifts: Optional[int] = None
    preferences: set[Slot] = field(default_factory=set)


@dataclass
class Scenario:
    """Opis problemu grafiku: dni, zmiany, wymagana obsada, pracownicy, wagi kar."""
    name: str
    days: list[str]
    shifts: list[str]
    required_staff: int
    max_shifts_per_day: int
    employees: list[Employee]
    weights: dict[str, float] = field(default_factory=dict)
    # Nadpisanie wymaganej obsady dla konkretnej zmiany. Klucz to nazwa zmiany.
    # Brak klucza oznacza uzycie globalnej wartosci required_staff.
    required_staff_per_shift: dict[str, int] = field(default_factory=dict)

    @property
    def slots(self) -> list[Slot]:
        """Lista wszystkich slotow (dzien, zmiana) w scenariuszu."""
        return [(d, s) for d in self.days for s in self.shifts]

    def required_staff_for(self, shift: str) -> int:
        """Zwraca liczbe pracownikow wymaganych na danej zmianie.

        Najpierw sprawdza required_staff_per_shift, a gdy nie ma tam wpisu,
        zwraca globalna wartosc required_staff.
        """
        return self.required_staff_per_shift.get(shift, self.required_staff)


@dataclass
class ExperimentConfig:
    """Komplet parametrow jednego uruchomienia algorytmu genetycznego."""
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
    """Zestaw eksperymentow korzystajacych z jednego pliku scenariusza.

    Tworzony przez app.config_loader.load_experiments. DAG-i uzywaja go do
    rozgalezienia na jeden zmapowany task per eksperyment, gdzie wszystkie
    czytaja ten sam scenariusz z dysku.
    """
    scenario_file: str
    experiments: list[ExperimentConfig]


@dataclass
class FitnessResult:
    """Rozbicie kosztu pojedynczego grafiku. Mniej znaczy lepiej, 0 oznacza idealnie.

    Pola z koncowka _penalty to wazone kary (liczba naruszen razy waga), a pola
    z koncowka _count to surowe liczniki naruszen przed pomnozeniem przez wage.
    Kary twarde, miekkie oraz calkowita sa wyliczane z pojedynczych skladnikow,
    dzieki czemu kazdy skladnik ma jedno zrodlo prawdy.
    """
    understaffed_shift_penalty: float
    unavailable_employee_penalty: float
    daily_limit_penalty: float
    fairness_penalty: float
    max_shifts_penalty: float
    preference_penalty: float
    # Surowe liczniki naruszen. Domyslnie 0, zeby starsze wywolania bez
    # licznikow nadal dzialaly.
    understaffed_shift_count: int = 0
    unavailable_employee_count: int = 0
    daily_limit_count: int = 0
    max_shifts_count: int = 0
    preference_miss_count: int = 0

    @property
    def hard_constraint_penalty(self) -> float:
        """Suma kar twardych (niedoobsadzenie, niedostepnosc, limit dzienny)."""
        return (
            self.understaffed_shift_penalty
            + self.unavailable_employee_penalty
            + self.daily_limit_penalty
        )

    @property
    def soft_constraint_penalty(self) -> float:
        """Suma kar miekkich (sprawiedliwosc, limit miesieczny, preferencje)."""
        return (
            self.fairness_penalty
            + self.max_shifts_penalty
            + self.preference_penalty
        )

    @property
    def total_penalty(self) -> float:
        """Kara calkowita: suma kar twardych i miekkich."""
        return self.hard_constraint_penalty + self.soft_constraint_penalty

    @property
    def hard_violation_count(self) -> int:
        """Laczna liczba naruszen twardych (suma surowych licznikow)."""
        return (
            self.understaffed_shift_count
            + self.unavailable_employee_count
            + self.daily_limit_count
        )

    @property
    def soft_violation_count(self) -> int:
        """Laczna liczba naruszen miekkich: przekroczenia limitu miesiecznego
        plus nietrafione preferencje.

        Sprawiedliwosc (fairness) jest ciaglym odchyleniem standardowym, a nie
        zliczalnym naruszeniem, wiec nie wlicza sie do tej sumy.
        """
        return self.max_shifts_count + self.preference_miss_count


@dataclass
class ExperimentResult:
    """Wynik jednego eksperymentu, czyli reprezentacja jednego wiersza CSV.

    Pola fitness, best_schedule i history sa puste w sciezce bledu
    (status == "blad"). Metoda to_csv_row splaszcza wynik do slownika gotowego
    do zapisania w CSV.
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
        """Zwraca plaski slownik gotowy do zapisu jako jeden wiersz CSV.

        Dla wierszy z status == "blad" kolumny kar zawieraja pusty string.
        """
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
        """Zamienia grafik z kluczami krotkowymi na format JSON.

        Klucz przyjmuje postac "dzien|zmiana", a wartoscia jest lista
        identyfikatorow pracownikow. Zwraca None, gdy nie ma grafiku.
        """
        if self.best_schedule is None:
            return None
        return {
            f"{day}|{shift}": list(emps)
            for (day, shift), emps in self.best_schedule.items()
        }
