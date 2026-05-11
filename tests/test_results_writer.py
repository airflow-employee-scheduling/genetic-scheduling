import csv
import json
from pathlib import Path

from app.config_loader import load_scenario
from app.experiment_runner import run_experiment
from app.models import ExperimentConfig
from app.results_writer import (
    CSV_FIELDNAMES,
    DAG_RUNS_CSV_FIELDNAMES,
    append_csv_row,
    append_dag_run_row,
    append_experiment_result,
    save_schedule_json,
)


def _default_scenario_path() -> Path:
    return Path(__file__).resolve().parents[1] / "configs" / "default_scenario.json"


def _sample_experiment_result():
    scenario = load_scenario(_default_scenario_path())
    config = ExperimentConfig(
        experiment_id="writer-test",
        scenario_name=scenario.name,
        population_size=6,
        generations=3,
        mutation_rate=0.1,
        crossover_rate=0.7,
        tournament_size=2,
        elitism_count=1,
        seed=1,
    )
    return run_experiment(config, scenario, implementation="natywna")


def test_append_csv_row_creates_file_with_header(tmp_path: Path):
    csv_path = tmp_path / "out.csv"
    append_csv_row({"identyfikator_eksperymentu": "a", "status": "sukces"}, csv_path)
    text = csv_path.read_text(encoding="utf-8")
    assert text.splitlines()[0].split(",") == CSV_FIELDNAMES


def test_append_csv_row_appends_without_duplicating_header(tmp_path: Path):
    csv_path = tmp_path / "out.csv"
    append_csv_row({"identyfikator_eksperymentu": "a"}, csv_path)
    append_csv_row({"identyfikator_eksperymentu": "b"}, csv_path)
    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert [r["identyfikator_eksperymentu"] for r in rows] == ["a", "b"]


def test_save_schedule_json_writes_pretty_json(tmp_path: Path):
    target_dir = tmp_path / "schedules"
    schedule = {"poniedzialek|rano": ["P1", "P2"]}
    written = save_schedule_json(schedule, "exp-123", target_dir)
    assert written == target_dir / "exp-123.json"
    loaded = json.loads(written.read_text(encoding="utf-8"))
    assert loaded == schedule


def test_save_schedule_json_returns_none_for_missing_schedule(tmp_path: Path):
    assert save_schedule_json(None, "exp-x", tmp_path / "schedules") is None


def test_append_csv_row_safe_under_parallel_processes(tmp_path: Path):
    """Regresja: wiele tasków Airflow appenduje równolegle (osobne procesy).

    Reprodukuje błąd zaobserwowany w rest_results.csv, gdzie powtórzony
    nagłówek wylądował w środku pliku. ``ProcessPoolExecutor`` modeluje
    rzeczywistą współbieżność dynamic task mappingu (każdy zmapowany task to
    osobny proces, nie tylko osobny wątek)."""
    from concurrent.futures import ProcessPoolExecutor

    csv_path = tmp_path / "concurrent.csv"
    rows = [
        {"identyfikator_eksperymentu": f"exp{i:02d}", "status": "sukces"}
        for i in range(20)
    ]

    with ProcessPoolExecutor(max_workers=8) as pool:
        list(pool.map(append_csv_row, rows, [csv_path] * len(rows)))

    lines = csv_path.read_text(encoding="utf-8").splitlines()
    header_lines = [line for line in lines if line.startswith("implementacja,")]
    data_lines = [line for line in lines if line and not line.startswith("implementacja,")]
    assert len(header_lines) == 1, f"oczekiwano 1 nagłówka, jest {len(header_lines)}"
    assert len(data_lines) == len(rows), f"oczekiwano {len(rows)} wierszy danych, jest {len(data_lines)}"

    with csv_path.open(encoding="utf-8") as f:
        parsed = list(csv.DictReader(f))
    assert sorted(r["identyfikator_eksperymentu"] for r in parsed) == sorted(
        r["identyfikator_eksperymentu"] for r in rows
    )


def test_append_dag_run_row_creates_file_with_header(tmp_path: Path):
    csv_path = tmp_path / "dag_runs.csv"
    append_dag_run_row(
        {
            "identyfikator_uruchomienia": "smoke_1",
            "dag_id": "native_employee_scheduling_dag",
            "implementacja": "natywna",
            "liczba_eksperymentow": 6,
            "czas_calego_daga_sekundy": 12.34,
        },
        csv_path,
    )
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    assert lines[0].split(",") == DAG_RUNS_CSV_FIELDNAMES
    assert len(lines) == 2  # nagłówek + 1 wiersz


def test_append_dag_run_row_appends_without_duplicating_header(tmp_path: Path):
    csv_path = tmp_path / "dag_runs.csv"
    append_dag_run_row({"identyfikator_uruchomienia": "r1"}, csv_path)
    append_dag_run_row({"identyfikator_uruchomienia": "r2"}, csv_path)
    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert [r["identyfikator_uruchomienia"] for r in rows] == ["r1", "r2"]


def test_append_experiment_result_writes_both_outputs(tmp_path: Path):
    csv_path = tmp_path / "native_results.csv"
    schedules_dir = tmp_path / "schedules"
    result = _sample_experiment_result()

    append_experiment_result(result, csv_path, schedules_dir)

    assert csv_path.exists()
    schedule_path = schedules_dir / f"{result.experiment_id}.json"
    assert schedule_path.exists()
    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["identyfikator_eksperymentu"] == result.experiment_id
    assert rows[0]["status"] == "sukces"
