# Optymalizacja grafiku pracownikow w Apache Airflow

Projekt na przedmiot "Obliczenia rozproszone w klastrach i gridach", Wariant A.

Aplikacja uklada grafik pracownikow za pomoca algorytmu genetycznego, a Apache
Airflow pelni role orkiestratora wielu rownoleglych eksperymentow. Ten sam
algorytm jest uruchamiany na dwa sposoby, co pozwala porownac ich wydajnosc:

- implementacja natywna: obliczenia wykonuja sie bezposrednio w taskach Pythona
  workera Airflow,
- implementacja REST: task Airflow wysyla zadanie HTTP do osobnego serwisu
  FastAPI, ktory wykonuje obliczenia i zwraca wynik.

Wyniki sa zapisywane do plikow CSV i JSON, a skrypt generujacy wykresy tworzy
zestaw obrazow gotowych do raportu.

## Wymagania

- Docker oraz Docker Compose (uruchomienie Airflow i FastAPI),
- Python 3.11 lub nowszy (uruchomienie testow i wykresow lokalnie).

## Uruchomienie

```bash
docker compose up --build
```

Po starcie dostepne sa:

- panel Airflow: http://localhost:8080 (login `airflow`, haslo `airflow`),
- worker FastAPI: http://localhost:8000, sonda zywotnosci http://localhost:8000/health,
- dokumentacja API (Swagger): http://localhost:8000/docs.

W panelu Airflow uruchom DAG-i:

1. `native_employee_scheduling_dag` (implementacja natywna),
2. `rest_employee_scheduling_dag` (implementacja REST).

Kazdy DAG domyslnie uruchamia 6 eksperymentow na scenariuszu szybkim.

## Wybor zestawu eksperymentow

Kazdy DAG ma parametr `experiments_file` (lista rozwijana w panelu Airflow).
Domyslna wartosc to `experiments.json` (scenariusz szybki, 6 eksperymentow).
Aby uruchomic scenariusz miesieczny (14 eksperymentow):

1. przy DAG-u wybierz "Trigger DAG w/ config",
2. w formularzu wybierz z listy `experiments_monthly.json` albo wklej konfiguracje:

   ```json
   {"experiments_file": "experiments_monthly.json"}
   ```

3. zatwierdz uruchomienie.

Plik scenariusza jest pobierany z wybranego pliku eksperymentow, nie trzeba go
podawac osobno.

## Scenariusze

Scenariusz szybki (`configs/default_scenario.json`):
6 pracownikow, 7 dni, 2 zmiany dziennie (rano, popoludnie), wymagana obsada
2 osoby na zmiane. Sluzy do szybkiego uruchomienia i testow.

Scenariusz miesieczny (`configs/monthly_scenario.json`):
20 pracownikow, 30 dni, 3 zmiany dziennie (rano, popoludnie, noc), z roznymi
dostepnosciami, preferencjami i wymagana obsada zalezna od zmiany. Dzien
pierwszy traktowany jest jako poniedzialek, kolejne dni zachowuja cykl tygodnia.
Bardziej realistyczny, uzywany do analizy w raporcie.

Identyfikatory dni i zmian uzywaja znakow ASCII (np. `poniedzialek`, `rano`),
poniewaz trafiaja do kluczy w plikach JSON i nazw kolumn.

## Wyniki

DAG-i zapisuja wyniki do katalogu `results/`:

- `native_results.csv` i `rest_results.csv`: jeden wiersz na eksperyment,
- `schedules/{experiment_id}.json`: najlepszy znaleziony grafik,
- `dag_runs.csv`: jeden wiersz na uruchomienie DAG-a, z czasem calego DAG-a oraz
  agregatami (liczba sukcesow i bledow, najlepsza i srednia kara).

Wiersz wynikow zawiera parametry eksperymentu, czas wykonania, status, wartosci
kar oraz liczniki naruszen. Pelna lista kolumn jest zdefiniowana w
`app/results_writer.py` (stale `CSV_FIELDNAMES` i `DAG_RUNS_CSV_FIELDNAMES`).

## Wykresy

```bash
python plots/generate_plots.py
```

Skrypt czyta pliki CSV z `results/` i zapisuje do `plots/output/` osiem
wykresow uzywanych w raporcie:

| Plik | Opis |
|---|---|
| `dag_duration_native_vs_rest.png` | Czas calego DAG-a dla scenariusza szybkiego i miesiecznego, natywna obok REST |
| `duration_native_vs_rest__scenariusz_miesieczny_20p_30d_3z.png` | Czas wykonania kazdego eksperymentu miesiecznego |
| `total_penalty_native_vs_rest__scenariusz_miesieczny_20p_30d_3z.png` | Kara calkowita rozwiazania per eksperyment miesieczny |
| `population_size_impact__scenariusz_miesieczny_20p_30d_3z.png` | Wplyw rozmiaru populacji na jakosc |
| `generations_impact__scenariusz_miesieczny_20p_30d_3z.png` | Wplyw liczby generacji na jakosc |
| `mutation_rate_impact__scenariusz_miesieczny_20p_30d_3z.png` | Wplyw wspolczynnika mutacji na jakosc |
| `rest_overhead__scenariusz_miesieczny_20p_30d_3z.png` | Narzut czasowy REST wzgledem implementacji natywnej |
| `scenario_quick_vs_monthly.png` | Porownanie sredniego czasu eksperymentu miedzy scenariuszami |

Wykresy wplywu pojedynczego parametru (populacja, generacje, mutacja) korzystaja
z metody one-factor-at-a-time: uzywaja tylko eksperymentow z odpowiedniej grupy,
dzieki czemu pokazuja efekt jednego parametru bez mieszania grup.

Skrypt wymaga, by wczesniej powstaly pliki CSV, wiec najpierw uruchom DAG-i.

## Testy lokalne

```bash
pip install -r requirements.txt
python -m pytest -v
```

Testy sprawdzaja logike z katalogu `app/` w izolacji i nie wymagaja Airflow.

## Struktura projektu

```
app/                  logika obliczeniowa (czysty Python)
  models.py           modele domeny (Employee, Scenario, wyniki)
  config_loader.py    wczytywanie scenariuszy i eksperymentow z JSON
  schedule_generator.py  losowy grafik oraz operatory GA
  fitness.py          funkcja kosztu (kary twarde i miekkie)
  genetic_algorithm.py   petla ewolucyjna algorytmu genetycznego
  experiment_runner.py   uruchomienie eksperymentu z pomiarem czasu
  results_writer.py   zapis wynikow do CSV i JSON
  api_worker.py       serwis FastAPI (/health, /run-experiment)
dags/                 definicje DAG-ow Airflow (natywny i REST)
configs/              scenariusze i listy eksperymentow w JSON
plots/                generator wykresow i katalog wyjsciowy
results/              wyniki CSV i JSON (gitignored)
tests/                testy jednostkowe
docker-compose.yml    definicja uslug (Postgres, Airflow, FastAPI)
Dockerfile.airflow    obraz Airflow
Dockerfile.api        obraz workera FastAPI
requirements.txt      zaleznosci Pythona
```

## Stos technologiczny

- Python 3.11,
- Apache Airflow 2.10.5 (LocalExecutor),
- PostgreSQL 16 (baza metadanych Airflow),
- FastAPI i Uvicorn (worker REST),
- pandas i matplotlib (wykresy),
- pytest (testy).
