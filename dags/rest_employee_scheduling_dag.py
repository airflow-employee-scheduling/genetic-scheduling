"""DAG Airflow, implementacja B (REST).

Kazdy task eksperymentu wysyla HTTP POST do workera FastAPI pod adresem
API_WORKER_URL zamiast uruchamiac algorytm w procesie Airflow. Worker wykonuje
ten sam algorytm i zwraca wynik jako JSON.

Wyjscia:
- results/rest_results.csv: jeden wiersz na eksperyment,
- results/schedules/{experiment_id}.json: najlepszy grafik na eksperyment,
- results/dag_runs.csv: jeden wiersz na uruchomienie DAG-a.
"""
from __future__ import annotations

import os
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from airflow.decorators import dag, task
from airflow.models.param import Param
from airflow.operators.python import get_current_context

CONFIGS_DIR = Path("/opt/airflow/configs")
RESULTS_DIR = Path("/opt/airflow/results")
CSV_PATH = RESULTS_DIR / "rest_results.csv"
SCHEDULES_DIR = RESULTS_DIR / "schedules"
DAG_RUNS_CSV = RESULTS_DIR / "dag_runs.csv"

DEFAULT_API_WORKER_URL = "http://api-worker:8000"
# Wiekszy timeout, bo scenariusz miesieczny (pop=150, gen=100) moze liczyc sie
# po stronie workera FastAPI od kilkunastu do kilkudziesieciu sekund.
REQUEST_TIMEOUT_SECONDS = 600
IMPLEMENTATION_LABEL = "REST"

DEFAULT_ARGS = {
    "owner": "scheduling",
    "retries": 2,
    "retry_delay": timedelta(seconds=30),
}


@dag(
    dag_id="rest_employee_scheduling_dag",
    description="Wykonanie eksperymentow GA przez REST/FastAPI.",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args=DEFAULT_ARGS,
    tags=["scheduling", "rest", "genetic-algorithm"],
    params={
        "experiments_file": Param(
            "experiments.json",
            type="string",
            title="Plik konfiguracji eksperymentow",
            description=(
                "Nazwa pliku JSON w folderze configs/. "
                "Wybierz experiments.json dla szybkiego scenariusza (6 prac., 7 dni) "
                "lub experiments_monthly.json dla scenariusza miesiecznego "
                "(20 prac., 30 dni, 3 zmiany)."
            ),
            enum=["experiments.json", "experiments_monthly.json"],
        ),
    },
)
def rest_employee_scheduling_dag() -> None:

    @task
    def load_experiment_specs() -> list[dict]:
        """Wczytuje plik eksperymentow wskazany przez parametr experiments_file
        i zwraca liste slownikow. Kazdy slownik niesie pole scenario_file.
        """
        from app.config_loader import load_experiments

        context = get_current_context()
        experiments_file = context["params"]["experiments_file"]
        batch = load_experiments(CONFIGS_DIR / experiments_file)
        return [
            {**asdict(experiment), "scenario_file": batch.scenario_file}
            for experiment in batch.experiments
        ]

    @task
    def run_one_experiment_via_rest(experiment_spec: dict) -> dict:
        """Wysyla specyfikacje eksperymentu do workera FastAPI i zapisuje odpowiedz.

        Odpowiedz workera (wiersz CSV i najlepszy grafik) jest zapisywana
        lokalnie po stronie Airflow.
        """
        import requests

        from app.results_writer import append_csv_row, save_schedule_json

        api_url = os.environ.get("API_WORKER_URL", DEFAULT_API_WORKER_URL)
        response = requests.post(
            f"{api_url}/run-experiment",
            json=experiment_spec,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()

        append_csv_row(payload["csv_row"], CSV_PATH)
        save_schedule_json(
            payload.get("best_schedule_json"),
            experiment_spec["experiment_id"],
            SCHEDULES_DIR,
        )
        return payload["csv_row"]

    @task
    def summarize(rows: list[dict]) -> dict:
        """Agreguje wyniki taskow: liczba eksperymentow, sukcesow i najlepsza kara.

        Wynik trafia do logow Airflow.
        """
        successful_experiments = sum(1 for row in rows if row.get("status") == "sukces")
        best_total_penalty = min(
            (float(row["kara_calkowita"]) for row in rows
             if row.get("status") == "sukces" and row.get("kara_calkowita") != ""),
            default=None,
        )
        return {
            "experiments_total": len(rows),
            "experiments_successful": successful_experiments,
            "best_total_penalty": best_total_penalty,
            "csv_path": str(CSV_PATH),
        }

    @task(trigger_rule="all_done")
    def record_dag_run(rows: list[dict], experiment_specs: list[dict]) -> dict:
        """Zapisuje jeden wiersz do results/dag_runs.csv z czasem i agregatami DAG-a.

        Reguly trigger_rule="all_done" sprawiaja, ze task uruchamia sie takze,
        gdy czesc eksperymentow zakonczyla sie bledem.
        """
        from app.results_writer import append_dag_run_row

        context = get_current_context()
        dag_run = context["dag_run"]
        experiments_file = context["params"]["experiments_file"]
        scenario_file = experiment_specs[0]["scenario_file"] if experiment_specs else ""

        end_time = datetime.now(timezone.utc)
        start_time = dag_run.start_date or end_time
        duration = (end_time - start_time).total_seconds()

        valid_rows = [r for r in rows if r]
        success_count = sum(1 for r in valid_rows if r.get("status") == "sukces")
        error_count = sum(1 for r in valid_rows if r.get("status") == "blad")
        penalties = [
            float(r["kara_calkowita"]) for r in valid_rows
            if r.get("status") == "sukces" and r.get("kara_calkowita") not in ("", None)
        ]

        row = {
            "identyfikator_uruchomienia": dag_run.run_id,
            "dag_id": dag_run.dag_id,
            "implementacja": IMPLEMENTATION_LABEL,
            "plik_eksperymentow": experiments_file,
            "plik_scenariusza": scenario_file,
            "liczba_eksperymentow": len(experiment_specs),
            "czas_startu": start_time.isoformat(),
            "czas_zakonczenia": end_time.isoformat(),
            "czas_calego_daga_sekundy": duration,
            "liczba_sukcesow": success_count,
            "liczba_bledow": error_count,
            "najlepsza_kara_calkowita": min(penalties) if penalties else "",
            "srednia_kara_calkowita": (sum(penalties) / len(penalties)) if penalties else "",
        }
        append_dag_run_row(row, DAG_RUNS_CSV)
        return row

    # Budowa grafu zadan. .expand() tworzy jeden zmapowany task
    # run_one_experiment_via_rest na kazdy element listy experiment_specs,
    # czyli rozgalezia wywolania REST rownolegle (dynamic task mapping).
    experiment_specs = load_experiment_specs()
    rows = run_one_experiment_via_rest.expand(experiment_spec=experiment_specs)
    summarize(rows)
    record_dag_run(rows=rows, experiment_specs=experiment_specs)


rest_employee_scheduling_dag()
