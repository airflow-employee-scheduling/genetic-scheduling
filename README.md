# Employee Scheduling — Apache Airflow + Genetic Algorithm

Projekt akademicki na przedmiot **Obliczenia rozproszone w klastrach i gridach**, Wariant A.
Demonstruje wykorzystanie **Apache Airflow** jako orkiestratora wielu równoległych
eksperymentów algorytmu genetycznego optymalizującego grafik pracowników, oraz
porównuje wykonanie natywne z wariantem REST opartym o FastAPI.

## Cel aplikacji

Aplikacja eksperymentalno-obliczeniowa (nie HR-owa). Trzy główne cele:

1. Pokazać Airflow jako narzędzie orkiestracji wielu niezależnych zadań obliczeniowych
   (dynamic task mapping, retry, logi, monitorowanie, agregacja wyników).
2. Zaimplementować metaheurystykę (algorytm genetyczny) rozwiązującą problem
   układania grafiku z ograniczeniami twardymi i miękkimi.
3. Porównać dwa sposoby uruchamiania tego samego algorytmu z poziomu Airflow:
   - **(a) natywnie** — task Pythona w workerze Airflow,
   - **(b) przez REST** — task wysyła HTTP POST do osobnego serwisu FastAPI.

## Architektura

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

Wspólny mountowany volume `configs/`, `app/`, `results/` jest widoczny zarówno
przez worker Airflow, jak i FastAPI — dzięki temu obie strony pracują na tych
samych plikach scenariuszy i zapisują wyniki w tym samym layout.

## Struktura projektu

```
.
├── app/                          # logika obliczeniowa (czysty Python)
│   ├── models.py                 # Employee, Scenario, ExperimentConfig,
│   │                             # FitnessResult, ExperimentResult
│   ├── config_loader.py          # ładowanie JSON-ów scenariuszy/eksperymentów
│   ├── schedule_generator.py     # losowy grafik + operatory GA
│   ├── fitness.py                # funkcja kosztu (kary twarde + miękkie)
│   ├── genetic_algorithm.py      # GA: selekcja, krzyżowanie, mutacja, elityzm
│   ├── experiment_runner.py      # run_experiment() → ExperimentResult
│   ├── results_writer.py         # CSV + JSON, lock przy współbieżnym appendzie
│   └── api_worker.py             # FastAPI: /health, /run-experiment
├── dags/
│   ├── native_employee_scheduling_dag.py
│   └── rest_employee_scheduling_dag.py
├── configs/
│   ├── default_scenario.json         # 6 prac. × 7 dni × 2 zmiany (szybki)
│   ├── scenariusz_miesieczny.json    # 20 prac. × 30 dni × 3 zmiany (realistyczny)
│   ├── experiments.json              # 6 konfiguracji GA dla szybkiego scenariusza
│   └── experiments_monthly.json      # 14 konfiguracji GA dla scenariusza miesięcznego
├── plots/
│   ├── generate_plots.py
│   └── output/                   # PNG-i (gitignored)
├── results/                      # CSV + JSON (gitignored)
│   ├── schedules/                # najlepszy grafik per experiment_id
│   ├── native_results.csv
│   ├── rest_results.csv
│   └── dag_runs.csv              # jeden wiersz per uruchomienie DAG-a
├── tests/                        # 42 testy jednostkowe
├── docs/
│   ├── IMPLEMENTATION_PLAN.md
│   └── TASKS.md
├── docker-compose.yml
├── Dockerfile.airflow
├── Dockerfile.api
├── requirements.txt
├── pyproject.toml                # konfiguracja pytest
├── CLAUDE.md
└── README.md
```

## Wymagania

- Docker + Docker Compose (do uruchomienia Airflow + FastAPI)
- Python 3.11+ (do uruchomienia testów i wykresów lokalnie)

## Szybki start

```bash
docker compose up --build
```

Po starcie:

- Airflow UI: <http://localhost:8080> (login `airflow` / hasło `airflow`)
- FastAPI worker: <http://localhost:8000>, healthcheck: <http://localhost:8000/health>
- Dokumentacja API: <http://localhost:8000/docs>

W UI Airflow odpal kolejno:

1. `native_employee_scheduling_dag` — kliknij ▶ (Trigger DAG).
2. Poczekaj na ukończenie wszystkich zmapowanych tasków.
3. `rest_employee_scheduling_dag` — kliknij ▶.
4. Poczekaj na ukończenie.

Każdy DAG domyślnie uruchamia **6 eksperymentów GA** (z `configs/experiments.json`,
szybki scenariusz). Po wybraniu `experiments_monthly.json` w parametrze
`experiments_file` (patrz „Wybór zestawu eksperymentów" niżej) uruchamia
**14 eksperymentów** na scenariuszu miesięcznym. Po jednym tasku per
konfiguracja — używamy dynamic task mappingu `.expand()`.

## Testy lokalne

```bash
pip install -r requirements.txt
python -m pytest -v
```

Testy są niezależne od Airflow — sprawdzają logikę w `app/` w izolacji.

## DAG-i

| DAG | Implementacja | Wyjście CSV |
|---|---|---|
| `native_employee_scheduling_dag` | task Pythona → `app.experiment_runner.run_experiment()` in-process | `results/native_results.csv` |
| `rest_employee_scheduling_dag` | task → `requests.post(API_WORKER_URL + "/run-experiment")` → FastAPI worker → `app.experiment_runner.run_experiment()` | `results/rest_results.csv` |

Struktura każdego DAG-a (cztery taski):

1. `load_experiment_specs` — wczytuje plik wskazany przez parametr
   `experiments_file` (przez `app.config_loader.load_experiments`), zwraca
   listę dictów (XCom-friendly).
2. `run_one_experiment[…]` — **dynamic task mapping** (`.expand()`) — jeden
   zmapowany task per konfiguracja, uruchamiane równolegle przez `LocalExecutor`.
3. `summarize` — agreguje wiersze z poprzednich tasków, loguje krótkie
   podsumowanie (do logów Airflow).
4. `zapisz_dag_run` — z `trigger_rule="all_done"` (uruchamia się także przy
   częściowych błędach). Zapisuje **jeden wiersz** do `results/dag_runs.csv`:
   `identyfikator_uruchomienia`, `dag_id`, `implementacja`,
   `plik_eksperymentow`, `plik_scenariusza`, `liczba_eksperymentow`,
   czasy startu/zakończenia, **`czas_calego_daga_sekundy`**,
   `liczba_sukcesow`, `liczba_bledow`, `najlepsza_kara_calkowita`,
   `srednia_kara_calkowita`.

REST DAG ma `retries=2` (vs `retries=1` w native) — odporność na chwilowe
problemy sieciowe między Airflow a workerem. REST request timeout = 600 s
(scenariusz miesięczny z `pop=150, gen=100` może wymagać kilkudziesięciu sekund).

## Wybór zestawu eksperymentów w Airflow

Każdy DAG ma **parametr `experiments_file`** (Airflow `Param` z listą rozwijaną).
Domyślnie używa `experiments.json` (szybki scenariusz, ~6 eksperymentów). Aby
uruchomić zestaw miesięczny:

1. W UI Airflow kliknij ▶ przy DAG-u (np. `native_employee_scheduling_dag`).
2. W oknie „Trigger DAG" kliknij **„Trigger DAG w/ config"**.
3. W formularzu wybierz z listy rozwijanej `experiments_monthly.json`
   *albo* wklej JSON:

   ```json
   {"experiments_file": "experiments_monthly.json"}
   ```

4. Kliknij **Trigger**.

Identycznie dla `rest_employee_scheduling_dag`. Plik scenariusza
(`scenario_file`) jest pobierany z wybranego pliku eksperymentów — nie trzeba
go podawać osobno.

## Konfiguracja eksperymentów

`configs/experiments.json` (szybki) i `configs/experiments_monthly.json`
(miesięczny) — listy konfiguracji GA. Każda zawiera:

| Pole | Opis |
|---|---|
| `experiment_id` | Unikalna nazwa eksperymentu (klucz dla CSV + JSON) |
| `population_size` | Liczba osobników w populacji GA |
| `generations` | Liczba pokoleń |
| `mutation_rate` | Prawdopodobieństwo mutacji per slot (0.0–1.0) |
| `crossover_rate` | Prawdopodobieństwo krzyżowania (0.0–1.0) |
| `tournament_size` | Rozmiar turnieju w selekcji |
| `elitism_count` | Ilu najlepszych osobników kopiować bez zmian |
| `seed` | Ziarno losowości — pełna powtarzalność |

`experiments.json` — 6 konfiguracji szybkiego scenariusza (baseline, większa
populacja, więcej pokoleń, wyższa mutacja, dwa warianty ziarna).

`experiments_monthly.json` — 14 konfiguracji w schemacie *one-factor-at-a-time*
dla scenariusza miesięcznego: cztery warianty `population_size` ∈ {30, 60, 100,
150}, trzy warianty `generations` ∈ {30, 60, 100}, cztery warianty
`mutation_rate` ∈ {0.05, 0.10, 0.20, 0.30}, trzy warianty ziarna ∈ {7, 1337,
2026} + 2 ekstrema (`lekki`, `intensywny`).

## Scenariusze problemu

Projekt zawiera **dwa scenariusze** — szybki (do demo i debug) oraz miesięczny
(realistyczny, do raportu).

### Scenariusz szybki — `configs/default_scenario.json`

Nazwa: `scenariusz_domyslny_6p_7d_2z`.

- 6 pracowników: `Jan`, `Anna`, `Piotr`, `Katarzyna` (pełna dostępność) +
  `Tomasz` (poranki w tygodniu + weekend), `Maria` (popołudnia w tygodniu + weekend)
- 7 dni: `poniedzialek`..`niedziela`
- 2 zmiany dziennie: `rano`, `popoludnie`
- Wymagana obsada: 2 osoby per zmiana (jednolite)
- Maks. 1 zmiana per pracownik per dzień

### Scenariusz miesięczny — `configs/scenariusz_miesieczny.json`

Nazwa: `scenariusz_miesieczny_20p_30d_3z`.

- 20 pracowników (Adam, Barbara, …, Urszula):
  - 12 z pełną dostępnością (część z preferencjami zmianowymi: rano / popołudnie / noc)
  - 4 tylko w dni robocze
  - 2 tylko w weekendy
  - 2 na urlopie przez 10 kolejnych dni (`dzien_10`..`dzien_19`)
- 30 dni: `dzien_01`..`dzien_30`.
  **`dzien_01` jest traktowany jako poniedziałek**, kolejne dni zachowują cykl
  tygodnia (`dzien_06`/`dzien_07` to pierwszy weekend, `dzien_13`/`dzien_14`
  drugi, itd.).
- 3 zmiany dziennie: `rano`, `popoludnie`, `noc`
- Wymagana obsada per zmiana (pole `required_staff_per_shift`):
  `rano=4`, `popoludnie=4`, `noc=2`
- Maks. 1 zmiana per pracownik per dzień; indywidualny limit miesięczny: 22

Identyfikatory dni i zmian używają wersji ASCII (bez polskich znaków
diakrytycznych), bo trafiają do kluczy w JSON-ach z najlepszymi grafikami i do
nazw kolumn — bezpieczniejsze w narzędziach analitycznych.

Wagi kar konfigurowalne w polu `weights` scenariusza.

## Funkcja kosztu

**Ograniczenia twarde** (waga ×100):

- `understaffed_shift_penalty` — brakująca obsada zmiany. Wymaganą obsadę
  podaje `scenario.required_staff_for(shift)` — fallback do globalnego
  `required_staff`, override przez `required_staff_per_shift` per nazwa zmiany.
- `unavailable_employee_penalty` — przypisanie pracownika niedostępnego w slocie
- `daily_limit_penalty` — przekroczenie `max_shifts_per_day`

**Ograniczenia miękkie** (waga ×1):

- `fairness_penalty` — odchylenie standardowe liczby zmian per pracownik
- `max_shifts_penalty` — przekroczenie indywidualnego limitu zmian
- `preference_penalty` — przypisanie poza listą preferencji

`total_penalty = hard_constraint_penalty + soft_constraint_penalty`. Mniej = lepiej.

## Algorytm genetyczny

- **Reprezentacja osobnika** — pełen grafik jako `dict[(dzien, zmiana), list[employee_id]]`.
- **Inicjalizacja** — losowa: każdy slot dostaje `required_staff_for(shift)`
  różnych pracowników (różna obsada per zmiana, jeśli scenariusz to definiuje).
- **Selekcja** — turniejowa o rozmiarze `tournament_size`.
- **Krzyżowanie** — one-point po liście slotów (z prawdopodobieństwem `crossover_rate`).
- **Mutacja** — per slot z prawdopodobieństwem `mutation_rate`, podmiana jednej osoby.
- **Elityzm** — kopiuje `elitism_count` najlepszych osobników bez zmian.
- **Best-so-far** — monitorowany przez całą ewolucję, zwracany jako wynik końcowy.

Kluczowe klasy/funkcje:

- `app.genetic_algorithm.run_ga(scenario, config) -> dict` — pętla ewolucyjna.
- `app.fitness.compute_penalty(schedule, scenario) -> FitnessResult` — funkcja kosztu.
- `app.experiment_runner.run_experiment(config, scenario, implementation) -> ExperimentResult` — wrapper z pomiarem czasu.

## Wyniki

Pliki produkowane przez DAG-i:

| Ścieżka | Zawartość |
|---|---|
| `results/native_results.csv` | Jeden wiersz per eksperyment z natywnego DAG-a |
| `results/rest_results.csv` | Jeden wiersz per eksperyment z REST DAG-a |
| `results/schedules/{experiment_id}.json` | Najlepszy grafik z eksperymentu (klucze `"dzien\|zmiana"`, np. `"poniedzialek\|rano"`) |
| `results/dag_runs.csv` | Jeden wiersz per **uruchomienie DAG-a** (czas całego DAG-a, agregaty) |

Kolumny `dag_runs.csv`: `identyfikator_uruchomienia`, `dag_id`,
`implementacja`, `plik_eksperymentow`, `plik_scenariusza`,
`liczba_eksperymentow`, `czas_startu`, `czas_zakonczenia`,
`czas_calego_daga_sekundy`, `liczba_sukcesow`, `liczba_bledow`,
`najlepsza_kara_calkowita`, `srednia_kara_calkowita`.

Kolumny CSV — polskie nazwy (jedyne źródło prawdy: `app.results_writer.CSV_FIELDNAMES`):

**Identyfikatory i parametry:** `implementacja`,
`identyfikator_eksperymentu`, `nazwa_scenariusza`, `rozmiar_populacji`,
`liczba_generacji`, `wspolczynnik_mutacji`, `wspolczynnik_krzyzowania`,
`ziarno_losowe`.

**Czas i status:** `najlepsza_generacja`, `czas_wykonania_sekundy`, `status`,
`komunikat_bledu`, `znacznik_czasu`.

**Wartości kar (kara = licznik × waga):** `kara_calkowita`,
`kara_ograniczen_twardych`, `kara_ograniczen_miekkich`,
`kara_sprawiedliwosci`.

**Surowe liczniki naruszeń:** `liczba_naruszen_twardych`,
`liczba_naruszen_miekkich`, `liczba_nieobsadzonych_zmian`,
`liczba_przypisan_niedostepnych_pracownikow`,
`liczba_przekroczen_limitu_dziennego`,
`liczba_przekroczen_limitu_miesiecznego`.

Zależność: każda kara to licznik pomnożony przez odpowiednią wagę z pola
`weights` w scenariuszu (np. `kara_ograniczen_twardych =
liczba_naruszen_twardych × 100` przy domyślnych wagach). `liczba_naruszen_miekkich`
obejmuje przekroczenia limitu miesięcznego oraz nietrafione preferencje — **nie
wlicza `fairness`**, które jest ciągłym odchyleniem standardowym, a nie
zliczalnym zdarzeniem.

Wartości:
- `implementacja`: `natywna` albo `REST`
- `status`: `sukces` albo `blad` (wtedy kolumny kar są puste, a `komunikat_bledu` ma format `TypBledu: szczegoly`)

Append jest **odporny na równoczesne zapisy** z kilku zmapowanych tasków —
`app/results_writer.py` używa `filelock` do serializacji `check + write_header + write_row`.

## Wykresy

```bash
python plots/generate_plots.py
```

Skrypt produkuje **trzy warstwy** wykresów:

**Per-scenariusz** (5 wykresów × każdy scenariusz w danych, nazwy plików
`{plot}__{scenariusz}.png`):

| Plik | Co pokazuje |
|---|---|
| `duration_native_vs_rest__{scenariusz}.png` | Czas wykonania per eksperyment, natywna obok REST |
| `total_penalty_native_vs_rest__{scenariusz}.png` | Kara całkowita per eksperyment |
| `population_size_impact__{scenariusz}.png` | Średnia kara w funkcji `rozmiar_populacji` |
| `generations_impact__{scenariusz}.png` | Średnia kara w funkcji `liczba_generacji` |
| `rest_overhead__{scenariusz}.png` | Narzut REST (REST − natywna) per eksperyment |

**Międzyscenariuszowe** (porównują szybki vs miesięczny):

| Plik | Co pokazuje |
|---|---|
| `scenario_quick_vs_monthly.png` | Średni czas eksperymentu per scenariusz × implementacja |
| `monthly_avg_experiment_time.png` | Średni czas eksperymentu dla scenariusza miesięcznego |

**Per uruchomienie DAG-a** (z `dag_runs.csv`):

| Plik | Co pokazuje |
|---|---|
| `dag_duration_native_vs_rest.png` | Czas całego DAG-a per uruchomienie, natywna vs REST |
| `dag_duration_vs_experiment_count.png` | Skalowanie czasu DAG-a względem liczby eksperymentów |

Filtrowanie per `nazwa_scenariusza` w wykresach per-scenariusz gwarantuje, że
dane z różnych scenariuszy nigdy nie są mieszane bez oznaczenia. Tytuły, osie i
legendy są w pełni po polsku.

Skrypt akceptuje `--results-dir` i `--output-dir`. Wymaga, żeby oba CSV-ki
istniały — odpal najpierw DAG-i.

## Jak projekt spełnia wymagania Wariantu A

| Wymaganie | Spełnione przez |
|---|---|
| Narzędzie do szeregowania zadań w klastrach/gridach | **Apache Airflow 2.10.5** w Docker Compose |
| Równoległe, gruboziarniste zadania obliczeniowe | Dynamic task mapping (`.expand()`) — 6 (szybki) lub 14 (miesięczny) niezależnych eksperymentów GA równolegle pod `LocalExecutor` |
| Klasa algorytmu z listy dopuszczonej przez Wariant A | **Metaheurystyka** — algorytm genetyczny dla problemu układania grafiku (NP-trudny problem optymalizacji kombinatorycznej) |
| Implementacja (a) — natywna | `native_employee_scheduling_dag` uruchamia GA in-process w taskach Pythona |
| Implementacja (b) — REST/RPC | `rest_employee_scheduling_dag` + osobny serwis FastAPI (`/run-experiment`) |
| Porównanie efektywności | `plots/generate_plots.py` — do 14 wykresów (5 per scenariusz × 2 scenariusze + 2 międzyscenariuszowe + 2 per uruchomienie DAG-a) |
| Konfigurowalność eksperymentów | `configs/experiments.json` (szybki) i `configs/experiments_monthly.json` (miesięczny), wybór scenariusza przez Airflow `Param` |

## Domyślne założenia

| Decyzja | Wartość |
|---|---|
| Python | 3.11 |
| Apache Airflow | 2.10.5, LocalExecutor |
| Postgres (metadane Airflow) | 16 |
| Reprezentacja osobnika GA | `dict[(dzien, zmiana), list[employee_id]]` |
| Selekcja | turniejowa |
| Krzyżowanie | one-point po liście slotów |
| Wagi kar | hard ×100, soft ×1 (konfigurowalne per scenariusz) |
| Per-shift required_staff | opcjonalne `required_staff_per_shift` (fallback do globalnego) |
| Format CSV | append, jeden plik per implementacja, lock przez `filelock` |
| Najlepszy grafik | JSON per `experiment_id` w `results/schedules/` |
| Pomiar DAG-a | `results/dag_runs.csv` — jeden wiersz per uruchomienie DAG-a |
| Liczba eksperymentów | 6 (szybki) lub 14 (miesięczny), wybór przez Airflow `Param` |
| DAG mapping | `dynamic task mapping` (`.expand()`) |
| REST timeout | 600s, retries=2 |

## Troubleshooting

**Dodałem zależność do `requirements.txt`, ale Airflow jej nie widzi.**
Pakiety trafiają do obrazu przy buildzie. Wymuś rebuild:

```bash
docker compose down
docker compose up --build -d
```

(Tylko `requirements.txt` wymusza rebuild; pliki w `app/` i `dags/` są
volume-mountowane i widoczne natychmiast.)

**`results/*.csv` ma duplikat nagłówka.**
Nie powinno się zdarzyć — `app/results_writer.py` używa `filelock`. Jeśli widzisz
duplikat, sprawdź, czy `filelock` jest w obrazie:

```bash
docker compose exec airflow-scheduler python -c "import filelock; print(filelock.__version__)"
```

**Wykresy się nie generują.**
Najpierw odpal oba DAG-i, żeby powstały oba CSV-ki. Skrypt rzuca
`FileNotFoundError` jeśli żaden CSV nie istnieje.

## Dalsze kroki

Projekt jest gotowy do raportu naukowego (analiza wyników, dyskusja wpływu
parametrów, narzut REST). Dodatkowe materiały i checklista etapów:
[docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md), [docs/TASKS.md](docs/TASKS.md).
