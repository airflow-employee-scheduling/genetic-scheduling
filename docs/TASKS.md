# Etapy projektu

## Krok 1 — Plan ✅
- [x] Plan implementacji, lista plików, plan testów, propozycje docs

## Krok 2 — MVP obliczeniowe ✅
- [x] Struktura folderów + .gitkeep
- [x] CLAUDE.md
- [x] docs/IMPLEMENTATION_PLAN.md
- [x] docs/TASKS.md
- [x] README.md (stub)
- [x] requirements.txt
- [x] pyproject.toml (konfiguracja pytest)
- [x] app/models.py
- [x] app/config_loader.py
- [x] configs/default_scenario.json
- [x] app/schedule_generator.py
- [x] app/fitness.py
- [x] app/genetic_algorithm.py
- [x] app/experiment_runner.py
- [x] tests/test_fitness.py
- [x] tests/test_schedule_generator.py
- [x] tests/test_genetic_algorithm.py
- [x] tests/test_experiment_runner.py
- [x] Dockerfile.airflow, Dockerfile.api, docker-compose.yml, .env.example
- [x] `pytest` zielony lokalnie (15/15)

## Krok 3 — Airflow + REST ✅
- [x] app/results_writer.py
- [x] app/api_worker.py (FastAPI)
- [x] configs/experiments.json
- [x] dags/native_employee_scheduling_dag.py
- [x] dags/rest_employee_scheduling_dag.py
- [x] tests/test_results_writer.py
- [x] tests/test_api_worker.py
- [x] Manualny smoke test obu DAG-ów (oba przeszły)
- [x] Naprawa race condition w `append_csv_row` (filelock + test ProcessPoolExecutor)

## Krok 4 — Wykresy + finisz ✅
- [x] plots/generate_plots.py
- [x] README pełny
- [x] Code review (manualny) + poprawki P2-P4

## Krok 5 — Polonizacja warstwy danych i prezentacji ✅
- [x] `configs/default_scenario.json` — polskie nazwy (dni, zmiany, pracownicy)
- [x] `configs/experiments.json` — polskie ID eksperymentów
- [x] CSV: polskie kolumny (`implementacja`, `identyfikator_eksperymentu`, …)
- [x] Wartości: `implementacja` ∈ {`natywna`, `REST`}, `status` ∈ {`sukces`, `blad`}
- [x] JSON-y najlepszych grafików: klucze `"poniedzialek|rano"` itd.
- [x] `plots/generate_plots.py` — polskie kolumny + polskie tytuły/osie/legendy
- [x] Wszystkie testy zaktualizowane (34/34 passed)
- [x] README + IMPLEMENTATION_PLAN spolonizowane

## Krok 6 — Rozbudowa: scenariusz miesięczny + pomiar DAG-a ✅
- [x] `app/models.py` — `Scenario.required_staff_per_shift` + helper `required_staff_for()`
- [x] `app/config_loader.py` — obsługa per-shift required_staff
- [x] `app/fitness.py`, `app/schedule_generator.py` — używają `required_staff_for(shift)`
- [x] `configs/scenariusz_miesieczny.json` — 20 prac., 30 dni, 3 zmiany (4/4/2)
- [x] `configs/experiments_monthly.json` — 14 eksperymentów (one-factor-at-a-time)
- [x] `app/results_writer.py` — `DAG_RUNS_CSV_FIELDNAMES`, `append_dag_run_row`
- [x] DAG-i: Airflow `Param` z dropdownem + task `zapisz_dag_run` (trigger_rule=all_done)
- [x] REST timeout 180 s → 600 s
- [x] `plots/generate_plots.py` — per-scenariusz + 2 cross-scenario + 2 dag-level
- [x] Testy: scenariusz miesięczny, experiments_monthly, per-shift required_staff,
      dag_runs CSV, smoke wykresów (41/41 passed)
- [x] Smoke test 4 runów w Dockerze (quick + monthly × native + REST)
- [x] README + IMPLEMENTATION_PLAN: dwa scenariusze, instrukcja Param, nowe wykresy

## Krok 7 — Liczniki naruszeń w CSV ✅
- [x] `FitnessResult` z 5 surowymi licznikami + properties `hard_violation_count`,
      `soft_violation_count` (fairness wyłączone — to ciągła wartość)
- [x] `compute_penalty` przekazuje liczniki (zero zmian w logice)
- [x] `ExperimentResult.to_csv_row` wystawia 6 nowych kolumn
- [x] `CSV_FIELDNAMES` rozszerzony o 6 kolumn (z 17 do 23)
- [x] Test spójności licznik × waga = kara
- [x] README + IMPLEMENTATION_PLAN: grupowanie kolumn, notka o fairness
- [x] `pytest` 42/42 passed
