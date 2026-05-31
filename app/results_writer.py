"""Zapis wynikow eksperymentow na dysk: wiersz CSV oraz najlepszy grafik w JSON.

Modul dziala na dwoch poziomach:
- niski poziom: append_csv_row i save_schedule_json operuja na zwyklych
  slownikach, dzieki czemu korzysta z nich zarowno DAG natywny (ma
  ExperimentResult), jak i DAG REST (ma odpowiedz JSON od workera),
- wysoki poziom: append_experiment_result to skrot dla strony natywnej.
"""
import csv
import json
from pathlib import Path
from typing import Any, Optional

from filelock import FileLock

from app.models import ExperimentResult

# Limit czasu na blokade pliku przy dopisywaniu wiersza CSV. Wystarczajaco
# dlugi, by obsluzyc obciazonych workerow Airflow, ale na tyle krotki, by
# ewentualny zakleszczenie ujawnilo sie jako blad, a nie zawieszenie taska.
_CSV_LOCK_TIMEOUT_SECONDS = 60

# Kolejnosc i nazwy kolumn w pliku wynikow eksperymentow. Stanowi jedyne zrodlo
# prawdy dla schematu CSV. Atrybuty dataclassow pozostaja po angielsku, a ich
# tlumaczenie na polskie nazwy kolumn odbywa sie w ExperimentResult.to_csv_row.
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
    # Surowe liczniki naruszen, uzupelnienie do wartosci kar (kara = licznik * waga).
    "liczba_naruszen_twardych",
    "liczba_naruszen_miekkich",
    "liczba_nieobsadzonych_zmian",
    "liczba_przypisan_niedostepnych_pracownikow",
    "liczba_przekroczen_limitu_dziennego",
    "liczba_przekroczen_limitu_miesiecznego",
]

# Kolejnosc kolumn w pliku results/dag_runs.csv (jeden wiersz na uruchomienie DAG-a).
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
    """Wspolne jadro dopisywania wiersza CSV pod blokada miedzyprocesowa."""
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
    """Dopisuje jeden wiersz do CSV wynikow, tworzac naglowek przy pierwszym zapisie.

    Zapis jest bezpieczny przy wspolbieznosci. Dynamic task mapping w Airflow
    odpala kazdy zmapowany task jako osobny proces, wiec naiwne sprawdzenie
    "czy plik istnieje" przed zapisem naglowka prowadzi do wyscigu i duplikatu
    naglowka. Sekwencja sprawdzenie naglowka, zapis naglowka i zapis wiersza
    jest serializowana pod blokada miedzyprocesowa (filelock).

    Klucze w row spoza CSV_FIELDNAMES sa ignorowane, a brakujace klucze
    zapisywane jako pusty string.
    """
    _append_row_with_lock(row, csv_path, CSV_FIELDNAMES)


def append_dag_run_row(row: dict[str, Any], csv_path: Path) -> None:
    """Dopisuje jeden wiersz do results/dag_runs.csv.

    Rowniez bezpieczne przy wspolbieznosci: gdyby DAG natywny i REST zakonczyly
    sie jednoczesnie, oba taski record_dag_run korzystaja z tego samego pliku
    blokady.
    """
    _append_row_with_lock(row, csv_path, DAG_RUNS_CSV_FIELDNAMES)


def save_schedule_json(
    schedule_json: Optional[dict[str, list[str]]],
    experiment_id: str,
    directory: Path,
) -> Optional[Path]:
    """Zapisuje najlepszy grafik jako plik {directory}/{experiment_id}.json.

    Zwraca sciezke zapisanego pliku albo None, gdy nie bylo grafiku do zapisu.
    """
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
    """Skrot dla strony natywnej: zapisuje jednoczesnie wiersz CSV i grafik JSON."""
    append_csv_row(result.to_csv_row(), csv_path)
    save_schedule_json(result.best_schedule_as_json_dict(), result.experiment_id, schedules_dir)
