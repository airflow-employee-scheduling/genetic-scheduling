"""Airflow DAG (implementacja A — natywna).

Uruchamia algorytm genetyczny bezpośrednio w taskach Pythona workera Airflow.
Używa dynamic task mappingu (``.expand()``), żeby uruchomić jeden task per
konfiguracja eksperymentu wczytana z pliku wskazanego przez parametr
``experiments_file`` (default: ``experiments.json``).

Wyjścia:
- ``results/native_results.csv`` — jeden wiersz per eksperyment.
- ``results/schedules/{experiment_id}.json`` — najlepszy grafik per eksperyment.
- ``results/dag_runs.csv`` — jeden wiersz per uruchomienie DAG-a (czas
  całkowity, liczba sukcesów/błędów, statystyki kary).
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from airflow.decorators import dag, task
from airflow.models.param import Param
from airflow.operators.python import get_current_context

CONFIGS_DIR = Path("/opt/airflow/configs")
RESULTS_DIR = Path("/opt/airflow/results")
CSV_PATH = RESULTS_DIR / "native_results.csv"
SCHEDULES_DIR = RESULTS_DIR / "schedules"
DAG_RUNS_CSV = RESULTS_DIR / "dag_runs.csv"

IMPLEMENTATION_LABEL = "natywna"

DEFAULT_ARGS = {
    "owner": "scheduling",
    "retries": 1,
    "retry_delay": timedelta(seconds=30),
}


@dag(
    dag_id="native_employee_scheduling_dag",
    description="Natywne wykonanie eksperymentów GA przez Airflow.",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args=DEFAULT_ARGS,
    tags=["scheduling", "native", "genetic-algorithm"],
    params={
        "experiments_file": Param(
            "experiments.json",
            type="string",
            title="Plik konfiguracji eksperymentów",
            description=(
                "Nazwa pliku JSON w folderze configs/. "
                "Wybierz experiments.json dla szybkiego scenariusza (6 prac., 7 dni) "
                "lub experiments_monthly.json dla scenariusza miesięcznego "
                "(20 prac., 30 dni, 3 zmiany)."
            ),
            enum=["experiments.json", "experiments_monthly.json"],
        ),
    },
)
def native_employee_scheduling_dag() -> None:

    @task
    def load_experiment_specs() -> list[dict]:
        """Wczytuje plik eksperymentów wskazany przez Param ``experiments_file``
        i zwraca listę dictów (Airflow XCom przenosi JSON, nie dataclassy).
        Każdy dict jest samowystarczalny — niesie ``scenario_file``."""
        from app.config_loader import load_experiments

        context = get_current_context()
        experiments_file = context["params"]["experiments_file"]
        batch = load_experiments(CONFIGS_DIR / experiments_file)
        return [
            {**asdict(experiment), "scenario_file": batch.scenario_file}
            for experiment in batch.experiments
        ]

    @task
    def run_one_experiment(experiment_spec: dict) -> dict:
        """Uruchamia jeden eksperyment GA in-process i zapisuje jego wiersz
        CSV oraz JSON z najlepszym grafikiem."""
        from app.config_loader import load_scenario
        from app.experiment_runner import run_experiment
        from app.models import ExperimentConfig
        from app.results_writer import append_experiment_result

        scenario = load_scenario(CONFIGS_DIR / experiment_spec["scenario_file"])
        config = ExperimentConfig(
            experiment_id=experiment_spec["experiment_id"],
            scenario_name=scenario.name,
            population_size=experiment_spec["population_size"],
            generations=experiment_spec["generations"],
            mutation_rate=experiment_spec["mutation_rate"],
            crossover_rate=experiment_spec["crossover_rate"],
            tournament_size=experiment_spec["tournament_size"],
            elitism_count=experiment_spec["elitism_count"],
            seed=experiment_spec["seed"],
        )

        result = run_experiment(config, scenario, implementation=IMPLEMENTATION_LABEL)
        append_experiment_result(result, CSV_PATH, SCHEDULES_DIR)
        return result.to_csv_row()

    @task
    def summarize(rows: list[dict]) -> dict:
        """Krótka agregacja — logowana w wyjściu taska, użyteczna do raportu."""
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
        """Zapisuje wiersz do ``results/dag_runs.csv`` z czasem całego DAG-a i
        agregatami. ``trigger_rule="all_done"`` ⇒ uruchamia się także przy
        częściowych błędach."""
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

    experiment_specs = load_experiment_specs()
    rows = run_one_experiment.expand(experiment_spec=experiment_specs)
    summarize(rows)
    record_dag_run(rows=rows, experiment_specs=experiment_specs)


native_employee_scheduling_dag()
