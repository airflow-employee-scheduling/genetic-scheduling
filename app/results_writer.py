"""Persist experiment outcomes to disk: CSV row and best-schedule JSON.

Two layers:
- Low-level: ``append_csv_row``, ``save_schedule_json`` operate on plain dicts
  so both the native DAG (which has ExperimentResult) and the REST DAG (which
  has the worker's JSON payload) can share them.
- High-level: ``append_experiment_result`` is sugar for the native side.
"""
import csv
import json
from pathlib import Path
from typing import Any, Optional

from filelock import FileLock

from app.models import ExperimentResult

# Timeout for the inter-process file lock used when appending CSV rows.
# Long enough to handle slow Airflow workers under load, short enough that a
# deadlock surfaces as a failure instead of hanging the task forever.
_CSV_LOCK_TIMEOUT_SECONDS = 60

# Polskie nazwy kolumn CSV — jedyne źródło prawdy dla schematu wyjściowego.
# Atrybuty dataclassów (np. ExperimentResult.total_penalty) pozostają po angielsku;
# tłumaczenie nazw zachodzi w ExperimentResult.to_csv_row().
CSV_FIELDNAMES: list[str] = [
    "implementacja",
    "identyfikator_eksperymentu",
    "nazwa_scenariusza",
    "rozmiar_populacji",
    "liczba_generacji",
    "wspolczynnik_mutacji",
    "wspolczynnik_krzyzowania",
    "ziarno_losowe",
    "najlepsza_generacja",
    "czas_wykonania_sekundy",
    "status",
    "komunikat_bledu",
    "znacznik_czasu",
    "kara_calkowita",
    "kara_ograniczen_twardych",
    "kara_ograniczen_miekkich",
    "kara_sprawiedliwosci",
    # Surowe liczniki naruszeń — uzupełnienie do wartości kar (kara = licznik × waga).
    "liczba_naruszen_twardych",
    "liczba_naruszen_miekkich",
    "liczba_nieobsadzonych_zmian",
    "liczba_przypisan_niedostepnych_pracownikow",
    "liczba_przekroczen_limitu_dziennego",
    "liczba_przekroczen_limitu_miesiecznego",
]

# Schemat dla results/dag_runs.csv — jeden wiersz per uruchomienie DAG-a.
DAG_RUNS_CSV_FIELDNAMES: list[str] = [
    "identyfikator_uruchomienia",
    "dag_id",
    "implementacja",
    "plik_eksperymentow",
    "plik_scenariusza",
    "liczba_eksperymentow",
    "czas_startu",
    "czas_zakonczenia",
    "czas_calego_daga_sekundy",
    "liczba_sukcesow",
    "liczba_bledow",
    "najlepsza_kara_calkowita",
    "srednia_kara_calkowita",
]


def _append_row_with_lock(
    row: dict[str, Any],
    csv_path: Path,
    fieldnames: list[str],
) -> None:
    """Wspólne jądro appendowania CSV z lockiem międzyprocesowym."""
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = csv_path.with_suffix(csv_path.suffix + ".lock")
    with FileLock(str(lock_path), timeout=_CSV_LOCK_TIMEOUT_SECONDS):
        needs_header = not csv_path.exists() or csv_path.stat().st_size == 0
        with csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            if needs_header:
                writer.writeheader()
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def append_csv_row(row: dict[str, Any], csv_path: Path) -> None:
    """Dopisuje jeden wiersz do CSV wyników eksperymentów, dopisując nagłówek
    przy pierwszym zapisie.

    **Bezpieczne przy współbieżnym zapisie**: dynamic task mapping w Airflow
    odpala każdy zmapowany task jako osobny proces, więc naiwny ``exists() →
    write_header`` race-uje i duplikuje nagłówek. Serializujemy
    ``sprawdzenie + zapis nagłówka + zapis wiersza`` pod międzyprocesowym
    lockiem (``filelock``).

    Dodatkowe klucze w ``row``, których nie ma w ``CSV_FIELDNAMES``, są
    ignorowane. Brakujące klucze trafiają jako pusty string.
    """
    _append_row_with_lock(row, csv_path, CSV_FIELDNAMES)


def append_dag_run_row(row: dict[str, Any], csv_path: Path) -> None:
    """Dopisuje jeden wiersz do ``results/dag_runs.csv``.

    Również bezpieczne przy współbieżnym zapisie — gdyby natywny i REST DAG
    skończyły się jednocześnie, oba taski ``zapisz_dag_run`` używają tego
    samego lockfile."""
    _append_row_with_lock(row, csv_path, DAG_RUNS_CSV_FIELDNAMES)


def save_schedule_json(
    schedule_json: Optional[dict[str, list[str]]],
    experiment_id: str,
    directory: Path,
) -> Optional[Path]:
    """Persist the best schedule as ``{directory}/{experiment_id}.json``.

    Returns the written path, or ``None`` if there was no schedule to write."""
    if schedule_json is None:
        return None
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{experiment_id}.json"
    target.write_text(json.dumps(schedule_json, indent=2), encoding="utf-8")
    return target


def append_experiment_result(
    result: ExperimentResult,
    csv_path: Path,
    schedules_dir: Path,
) -> None:
    """High-level helper for the native side: write both CSV row and JSON schedule."""
    append_csv_row(result.to_csv_row(), csv_path)
    save_schedule_json(result.best_schedule_as_json_dict(), result.experiment_id, schedules_dir)
