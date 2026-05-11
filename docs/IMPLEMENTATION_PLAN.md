# Plan implementacji

## 1. Kontekst akademicki

Projekt na przedmiot „Obliczenia rozproszone w klastrach i gridach", Wariant A.
Wariant A wymaga dwóch implementacji algorytmu obliczeniowego:
- (a) korzystającej z natywnych funkcji środowiska (Apache Airflow native),
- (b) korzystającej z REST/RPC (Airflow + FastAPI).

Narzędzie: **Apache Airflow** (2.10.5 na Pythonie 3.11, LocalExecutor, Postgres).

## 2. Cel aplikacji

Aplikacja eksperymentalno-obliczeniowa. Demonstruje wykorzystanie Apache Airflow
jako orkiestratora wielu zadań obliczeniowych — równoległej optymalizacji grafiku
pracowników z użyciem algorytmu genetycznego.

Przepływ:
1. `docker compose up --build` startuje Postgres, Airflow (webserver + scheduler), api-worker.
2. UI Airflow na `http://localhost:8080` (login: `airflow`/`airflow`).
3. Dwa DAG-i: `native_employee_scheduling_dag`, `rest_employee_scheduling_dag`.
4. Każdy DAG ma parametr `experiments_file` (Airflow `Param` z dropdownem) —
   domyślnie `experiments.json` (szybki, 6 eksperymentów), opcjonalnie
   `experiments_monthly.json` (miesięczny, 14 eksperymentów).
5. Plik eksperymentów wskazuje plik scenariusza (`scenario_file`); DAG mapuje
   listę konfiguracji na taski przez `.expand()`.
6. Wyniki: `results/native_results.csv`, `results/rest_results.csv`, najlepsze
   grafiki w `results/schedules/*.json`, pomiar DAG-ów w `results/dag_runs.csv`.
7. Wykresy: `python plots/generate_plots.py` → `plots/output/*.png` (per
   scenariusz, międzyscenariuszowe oraz per uruchomienie DAG-a).

## 3. Architektura

```
                    ┌─────────────────────────┐
                    │  Airflow Webserver       │
                    │  Airflow Scheduler        │
                    │   (LocalExecutor)         │
                    └────────────┬──────────────┘
                                 │
            ┌────────────────────┴─────────────────────┐
            ▼                                          ▼
  ┌──────────────────────┐               ┌──────────────────────┐
  │ native_DAG           │               │ rest_DAG             │
  │ task → app.runner    │               │ task → HTTP POST     │
  └──────────┬───────────┘               └──────────┬───────────┘
             │                                      │
             │ in-process call                      │ HTTP
             ▼                                      ▼
  ┌──────────────────────┐               ┌──────────────────────┐
  │ app/ (GA, fitness)   │               │ api-worker (FastAPI) │
  └──────────────────────┘               │  /run-experiment      │
                                         │  → app/ (GA, fitness)│
                                         └──────────────────────┘

                       ┌─────────────────────┐
                       │ Postgres (metadane) │
                       └─────────────────────┘
```

## 4. Model problemu

- **Employee**: `id`, `name`, `available_slots` (zbiór par `(dzien, zmiana)`),
  opcjonalne `max_shifts`, `preferences`.
- **Scenario**: `days`, `shifts`, `required_staff` (globalny fallback),
  `required_staff_per_shift` (opcjonalny override per nazwa zmiany),
  `max_shifts_per_day`, `employees`, `weights`. Helper
  `Scenario.required_staff_for(shift)` rozstrzyga, ile osób potrzeba na danym
  typie zmiany — najpierw szuka w `required_staff_per_shift`, w razie braku
  klucza zwraca globalny `required_staff`.
- **Schedule**: `dict[(dzien, zmiana), list[employee_id]]` — mapowanie slotu na
  listę przypisanych pracowników.
- **Slot**: para `(dzien, zmiana)`. Liczba slotów = `len(days) * len(shifts)`.

Projekt zawiera **dwa scenariusze** (oba w `configs/`):

1. **Szybki** — `default_scenario.json`, nazwa `scenariusz_domyslny_6p_7d_2z`.
   6 pracowników (`Jan`, `Anna`, `Piotr`, `Katarzyna`, `Tomasz`, `Maria`), 7 dni
   (`poniedzialek`..`niedziela`), 2 zmiany (`rano`, `popoludnie`),
   `required_staff=2`, `max_shifts_per_day=1`. Do demo i testów.

2. **Miesięczny** — `scenariusz_miesieczny.json`, nazwa
   `scenariusz_miesieczny_20p_30d_3z`. 20 pracowników (Adam…Urszula), 30 dni
   (`dzien_01`..`dzien_30`, `dzien_01` traktowany jako poniedziałek),
   3 zmiany (`rano`, `popoludnie`, `noc`), per-shift `required_staff_per_shift =
   {rano: 4, popoludnie: 4, noc: 2}`, indywidualny limit miesięczny 22 zmiany.
   Realistyczny — do raportu.

Identyfikatory dni i zmian używają ASCII (bez polskich diakrytyków) bo trafiają
do kluczy w JSON-ach (`"poniedzialek|rano"`) i są bezpieczniejsze w narzędziach
analitycznych. Etykiety w wykresach i dokumentacji mogą mieć polskie znaki.

## 5. Funkcja kosztu

**Ograniczenia twarde** (waga ×100):
- `understaffed_shift_penalty` — liczba brakujących osób w slotach.
- `unavailable_employee_penalty` — przypisania pracownika niedostępnego w slocie.
- `daily_limit_penalty` — przekroczenia `max_shifts_per_day` per pracownik per dzień.

**Ograniczenia miękkie** (waga ×1):
- `fairness_penalty` — odchylenie standardowe liczby zmian per pracownik.
- `max_shifts_penalty` — przekroczenia indywidualnego limitu `max_shifts` (jeśli zdefiniowany).
- `preference_penalty` — przypisania spoza listy preferencji (jeśli zdefiniowane).

`hard_constraint_penalty` = suma twardych; `soft_constraint_penalty` = suma miękkich;
`total_penalty` = hard + soft. Wagi są konfigurowalne w `scenario.weights`.

## 6. Algorytm genetyczny

- **Reprezentacja osobnika**: pełen `Schedule` (`dict[(dzien, zmiana), list[str]]`).
- **Inicjalizacja**: dla każdego slotu losuj `scenario.required_staff_for(shift)`
  różnych pracowników (obsada może być inna per zmiana).
- **Selekcja**: turniejowa o rozmiarze `tournament_size`.
- **Krzyżowanie**: one-point po liście slotów (`crossover_rate`).
- **Mutacja**: per slot z prawdopodobieństwem `mutation_rate`, podmień losową osobę na inną.
- **Elityzm**: kopiuj `elitism_count` najlepszych osobników bez zmian.
- **Najlepszy do tej pory**: monitorowany przez całą ewolucję, zwracany na końcu.

Parametry konfigurowalne: `population_size`, `generations`, `mutation_rate`,
`crossover_rate`, `tournament_size`, `elitism_count`, `seed`.

## 7. Dwa warianty wykonania

Każdy DAG ma identyczną strukturę 4 tasków:

1. **`load_experiment_specs`** — wczytuje plik wskazany przez `Param`
   `experiments_file` (przez `app.config_loader.load_experiments`), konwertuje
   listę `ExperimentConfig` na dicty (`asdict`) i wzbogaca o `scenario_file`.
2. **`run_one_experiment[…]`** — dynamic task mapping `.expand()` per
   konfiguracja. Tu jest różnica między wariantami (patrz niżej).
3. **`summarize`** — agregacja do logów (liczba sukcesów, najlepsza kara, itp).
4. **`zapisz_dag_run`** — z `trigger_rule="all_done"`, zapisuje wiersz do
   `results/dag_runs.csv` (czas całego DAG-a + agregaty). Uruchamia się także
   przy częściowych błędach.

### Wariant native (`native_employee_scheduling_dag`)
`run_one_experiment` importuje `app.experiment_runner.run_experiment` i odpala
GA in-process w procesie workera Airflow. `implementation="natywna"`.

### Wariant REST (`rest_employee_scheduling_dag`)
`run_one_experiment_via_rest` wysyła `POST /run-experiment` do
`api-worker:8000` (timeout 600 s, `retries=2`). Worker uruchamia tę samą
`run_experiment` i zwraca JSON. DAG zapisuje wynik lokalnie (CSV + JSON
grafiku). `implementation="REST"`.

### Wybór pliku eksperymentów

Oba DAG-i deklarują `params={"experiments_file": Param(...)}` z dropdownem
(`enum=["experiments.json", "experiments_monthly.json"]`). W UI „Trigger DAG
w/ config" → wybierz z listy. Z CLI:

```bash
docker compose exec airflow-scheduler airflow dags trigger \
  native_employee_scheduling_dag \
  --conf '{"experiments_file":"experiments_monthly.json"}'
```

## 8. Format wyników (CSV)

Polskie nazwy kolumn (jedyne źródło prawdy: `CSV_FIELDNAMES` w
[app/results_writer.py](../app/results_writer.py)) — pogrupowane logicznie:

- **identyfikatory i parametry:** `implementacja`, `identyfikator_eksperymentu`,
  `nazwa_scenariusza`, `rozmiar_populacji`, `liczba_generacji`,
  `wspolczynnik_mutacji`, `wspolczynnik_krzyzowania`, `ziarno_losowe`
- **czas i status:** `najlepsza_generacja`, `czas_wykonania_sekundy`, `status`,
  `komunikat_bledu`, `znacznik_czasu`
- **ważone kary** (`kara = licznik × waga`): `kara_calkowita`,
  `kara_ograniczen_twardych`, `kara_ograniczen_miekkich`, `kara_sprawiedliwosci`
- **surowe liczniki naruszeń:** `liczba_naruszen_twardych`,
  `liczba_naruszen_miekkich`, `liczba_nieobsadzonych_zmian`,
  `liczba_przypisan_niedostepnych_pracownikow`,
  `liczba_przekroczen_limitu_dziennego`, `liczba_przekroczen_limitu_miesiecznego`

`liczba_naruszen_miekkich = liczba_przekroczen_limitu_miesiecznego +
liczba_nietrafionych_preferencji` (preferencje nie są wystawione jako osobna
kolumna, ale wchodzą w sumę). **`fairness` jest ciągłym odchyleniem
standardowym, nie jest zliczalnym naruszeniem — nie wlicza się w
`liczba_naruszen_miekkich`.**

Wartości:
- `implementacja`: `natywna` (z natywnego DAG-a) albo `REST` (z REST DAG-a)
- `status`: `sukces` albo `blad`
- W wierszach z `status == "blad"` kolumny kar są pustymi stringami;
  `komunikat_bledu` ma format `f"{TypBledu}: {wiadomosc}"`.

Atrybuty dataclassów (`ExperimentResult.total_penalty`, `.duration_seconds`,
…) pozostają po angielsku — tłumaczenie nazw zachodzi dopiero w
`ExperimentResult.to_csv_row()`. To pozwala trzymać kod Pythona w idiomatycznym
angielskim, a użytkownik widzi tylko polskie etykiety.

Najlepszy grafik nie ma osobnej kolumny w CSV — jest zapisywany do
`results/schedules/{experiment_id}.json` jako słownik
`{"dzien|zmiana": [employee_id, ...]}`, np. `{"poniedzialek|rano": ["P1", "P3"]}`.
Ścieżka jest rekonstruowalna z `identyfikator_eksperymentu`, więc nie duplikujemy
jej w CSV.

## 9. Konfiguracja eksperymentów

Dwa pliki w `configs/`:

- **`experiments.json`** — **6 konfiguracji** dla scenariusza szybkiego: baseline,
  większa populacja, więcej pokoleń, wyższa mutacja, dwa warianty ziarna.
- **`experiments_monthly.json`** — **14 konfiguracji** dla scenariusza
  miesięcznego, w schemacie one-factor-at-a-time:
  - 4 warianty `population_size` ∈ {30, 60, 100, 150}
  - 3 warianty `generations` ∈ {30, 60, 100}
  - 4 warianty `mutation_rate` ∈ {0.05, 0.10, 0.20, 0.30}
  - 3 warianty `seed` ∈ {7, 1337, 2026}
  - 2 ekstrema: `lekki` (pop=30, gen=30) i `intensywny` (pop=150, gen=100)

Pole `scenario_file` w pliku eksperymentów wskazuje, którego scenariusza użyć.

## 9a. Pomiar wyników: `dag_runs.csv`

Wynik per uruchomienie DAG-a (jeden wiersz). Pola:
`identyfikator_uruchomienia`, `dag_id`, `implementacja`,
`plik_eksperymentow`, `plik_scenariusza`, `liczba_eksperymentow`,
`czas_startu`, `czas_zakonczenia`, `czas_calego_daga_sekundy`,
`liczba_sukcesow`, `liczba_bledow`, `najlepsza_kara_calkowita`,
`srednia_kara_calkowita`. Format zarządzany przez `DAG_RUNS_CSV_FIELDNAMES`
w `app/results_writer.py`; append przez `append_dag_run_row` z lockiem
międzyprocesowym (filelock).

## 9b. Wykresy (`plots/generate_plots.py`)

Trzy warstwy, generowane zawsze do `plots/output/`:

1. **Per-scenariusz** (5 typów × N scenariuszy w danych) — nazwy plików
   `{plot}__{scenariusz}.png`. Filtrowanie po `nazwa_scenariusza` zapewnia, że
   dane z różnych scenariuszy nigdy nie są mieszane bez oznaczenia.
   Typy: `duration_native_vs_rest`, `total_penalty_native_vs_rest`,
   `population_size_impact`, `generations_impact`, `rest_overhead`.
2. **Międzyscenariuszowe**: `scenario_quick_vs_monthly.png`,
   `monthly_avg_experiment_time.png`.
3. **Per uruchomienie DAG-a** (z `dag_runs.csv`):
   `dag_duration_native_vs_rest.png`, `dag_duration_vs_experiment_count.png`.

## 10. Stack technologiczny

- Python 3.11
- Apache Airflow 2.10.5 (LocalExecutor)
- Postgres 16 (metadane Airflow)
- FastAPI + Uvicorn (api-worker)
- Pydantic v2 (walidacja request/response REST)
- `filelock` (lock międzyprocesowy przy współbieżnym append do CSV)
- pytest (testy lokalne, 42 testy)
- pandas + matplotlib (wykresy)

## 11. Decyzje domyślne

| # | Decyzja | Wartość |
|---|---|---|
| D1 | Python | 3.11 |
| D2 | Airflow | 2.10.5, LocalExecutor |
| D3 | DB Airflow | Postgres 16 |
| D4 | Reprezentacja GA | dict slot → list[emp_id] |
| D5 | Selekcja | turniejowa |
| D6 | Domyślny scenariusz (szybki) | 6 pracowników × 7 dni × 2 zmiany |
| D7 | Wagi kar | hard ×100, soft ×1 (konfigurowalne) |
| D8 | CSV | append, nagłówek raz, plik per implementacja |
| D9 | Najlepszy grafik | JSON per experiment_id |
| D10 | Eksperymenty | 6 (szybki) lub 14 (miesięczny), wybór przez Param |
| D11 | DAG mapping | Airflow dynamic task mapping (`.expand()`) |
| D12 | REST | `requests` w tasku, timeout 600 s, retries=2 |
| D13 | Wykresy | matplotlib (bez seaborn) |
| D14 | Drugi scenariusz | `scenariusz_miesieczny_20p_30d_3z` (20 prac., 30 dni, 3 zmiany) |
| D15 | Per-shift `required_staff` | Opcjonalne pole `required_staff_per_shift` w scenariuszu (fallback do globalnego `required_staff`) |
| D16 | Mechanizm wyboru pliku eksperymentów | Airflow `Param` z `enum` (dropdown w UI) |
| D17 | Pomiar DAG-a | Task `zapisz_dag_run` z `trigger_rule="all_done"` zapisuje wiersz do `results/dag_runs.csv` |
| D18 | Per-scenariusz filtrowanie wykresów | Pliki nazwane `{plot}__{scenariusz}.png`, dane filtrowane po `nazwa_scenariusza` |
| D19 | REST timeout | 600s (dla scenariusza miesięcznego pop=150, gen=100) |
