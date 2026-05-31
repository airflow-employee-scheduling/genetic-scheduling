"""Generuje wybrane wykresy do raportu na podstawie plikow w results/.

Uzycie:
    python plots/generate_plots.py
    python plots/generate_plots.py --results-dir results --output-dir plots/output

Generowane sa wylacznie wykresy potrzebne w raporcie (8):

Z dag_runs.csv:
1. dag_duration_native_vs_rest.png: czas calego DAG-a per scenariusz.

Per eksperyment, scenariusz miesieczny:
2. duration_native_vs_rest__scenariusz_miesieczny_20p_30d_3z.png
3. total_penalty_native_vs_rest__scenariusz_miesieczny_20p_30d_3z.png
4. population_size_impact__scenariusz_miesieczny_20p_30d_3z.png  (OFAT: populacja)
5. generations_impact__scenariusz_miesieczny_20p_30d_3z.png      (OFAT: generacje)
6. rest_overhead__scenariusz_miesieczny_20p_30d_3z.png
7. mutation_rate_impact__scenariusz_miesieczny_20p_30d_3z.png    (OFAT: mutacja)

Miedzyscenariuszowy:
8. scenario_quick_vs_monthly.png

Filtrowanie one-factor-at-a-time (OFAT): wykresy wplywu pojedynczego parametru
(populacja, generacje, mutacja) uzywaja tylko eksperymentow z odpowiedniej
grupy OFAT, wskazanych jawnie po identyfikator_eksperymentu. Dzieki temu nie
mieszaja sie eksperymenty z innych grup, ktore przypadkiem maja te sama wartosc
parametru (np. baseline pop=60 nie wpadnie do wykresu generacji obok
eksperymentu generacyjnego pop=60).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # Backend headless, dziala w kontenerach i CI bez X-serwera.
import matplotlib.pyplot as plt
import pandas as pd

DEFAULT_RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"

NATIVE_CSV = "native_results.csv"
REST_CSV = "rest_results.csv"
DAG_RUNS_CSV = "dag_runs.csv"

# Kolumny CSV per eksperyment (patrz app/results_writer.py::CSV_FIELDNAMES).
COL_IMPLEMENTATION = "implementacja"
COL_EXPERIMENT_ID = "identyfikator_eksperymentu"
COL_SCENARIO_NAME = "nazwa_scenariusza"
COL_POPULATION_SIZE = "rozmiar_populacji"
COL_GENERATIONS = "liczba_generacji"
COL_MUTATION_RATE = "wspolczynnik_mutacji"
COL_DURATION = "czas_wykonania_sekundy"
COL_TOTAL_PENALTY = "kara_calkowita"
COL_STATUS = "status"

# Kolumny dag_runs.csv (patrz app/results_writer.py::DAG_RUNS_CSV_FIELDNAMES).
COL_DAG_DURATION = "czas_calego_daga_sekundy"
COL_DAG_EXPERIMENTS_FILE = "plik_eksperymentow"

STATUS_SUCCESS = "sukces"

# Nazwa scenariusza miesiecznego, czyli wartosc pola name z pliku scenariusza.
MONTHLY_SCENARIO_NAME = "scenariusz_miesieczny_20p_30d_3z"

# Mapowanie nazw technicznych na czytelne etykiety osi.
SCENARIO_NAME_TO_LABEL = {
    "scenariusz_domyslny_6p_7d_2z": "scenariusz domyślny",
    "scenariusz_miesieczny_20p_30d_3z": "scenariusz miesięczny",
}
EXPERIMENTS_FILE_TO_SCENARIO = {
    "experiments.json": "scenariusz szybki",
    "experiments_monthly.json": "scenariusz miesięczny",
}

# Grupy one-factor-at-a-time (eksperymenty miesieczne). Kazda grupa zmienia
# tylko jeden parametr, reszta pozostaje na poziomie baseline (mon01_bazowy).
POPULATION_OFAT_GROUP = [
    "mon02_populacja_30",
    "mon01_bazowy",
    "mon03_populacja_100",
    "mon04_populacja_150",
]
GENERATIONS_OFAT_GROUP = [
    "mon05_generacje_30",
    "mon01_bazowy",
    "mon06_generacje_100",
]
MUTATION_OFAT_GROUP = [
    "mon07_mutacja_005",
    "mon01_bazowy",
    "mon08_mutacja_020",
    "mon09_mutacja_030",
]

# Stala kolejnosc implementacji na wykresach (natywna przed REST).
IMPLEMENTATION_ORDER = ["natywna", "REST"]


# ---------- Loadery ----------

def load_results(results_dir: Path) -> pd.DataFrame:
    """Laczy oba pliki wynikow per eksperyment w jeden DataFrame z samymi sukcesami."""
    frames: list[pd.DataFrame] = []
    for filename in (NATIVE_CSV, REST_CSV):
        path = results_dir / filename
        if path.exists() and path.stat().st_size > 0:
            frames.append(pd.read_csv(path))
    if not frames:
        raise FileNotFoundError(
            f"Brak plikow CSV w {results_dir}. "
            f"Uruchom najpierw DAG-i Airflow, zeby powstaly {NATIVE_CSV} i {REST_CSV}."
        )
    combined = pd.concat(frames, ignore_index=True)
    return combined[combined[COL_STATUS] == STATUS_SUCCESS].copy()


def load_dag_runs(results_dir: Path) -> pd.DataFrame:
    """Wczytuje results/dag_runs.csv. Zwraca pusty DataFrame, gdy pliku nie ma."""
    path = results_dir / DAG_RUNS_CSV
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path)


# ---------- Helpery ----------

def _save_figure(fig: plt.Figure, output_path: Path) -> None:
    """Zapisuje wykres do pliku PNG, tworzac katalog wyjsciowy gdy trzeba."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=120)
    plt.close(fig)


def _order_implementation_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Ustawia kolumny implementacji w kolejnosci natywna, REST (jesli obecne)."""
    desired = [c for c in IMPLEMENTATION_ORDER if c in frame.columns]
    others = [c for c in frame.columns if c not in desired]
    return frame[desired + others]


# ---------- 1. Czas calego DAG-a per scenariusz ----------

def plot_dag_duration_by_scenario(dag_runs_df: pd.DataFrame, output_path: Path) -> None:
    """Os X to scenariusz (szybki, miesieczny), dwa slupki (natywna, REST)."""
    if dag_runs_df.empty or COL_DAG_DURATION not in dag_runs_df.columns:
        return
    work = dag_runs_df.copy()
    work["scenario_label"] = work[COL_DAG_EXPERIMENTS_FILE].map(EXPERIMENTS_FILE_TO_SCENARIO)
    work = work.dropna(subset=["scenario_label"])
    if work.empty:
        return
    pivot = work.pivot_table(
        index="scenario_label", columns=COL_IMPLEMENTATION,
        values=COL_DAG_DURATION, aggfunc="mean",
    )
    row_order = [s for s in ["scenariusz szybki", "scenariusz miesięczny"] if s in pivot.index]
    pivot = pivot.reindex(row_order)
    pivot = _order_implementation_columns(pivot)

    fig, ax = plt.subplots(figsize=(8, 5))
    pivot.plot(kind="bar", ax=ax)
    ax.set_xlabel("scenariusz")
    ax.set_ylabel("czas całego DAG-a [s]")
    ax.set_title("Czas wykonania całego DAG-a - scenariusz szybki i miesięczny")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=0)
    _save_figure(fig, output_path)


# ---------- 2-3, 6. Per eksperyment (scenariusz miesieczny) ----------

def plot_duration_monthly(monthly_df: pd.DataFrame, output_path: Path) -> None:
    """Czas wykonania kazdego eksperymentu miesiecznego, natywna obok REST."""
    if monthly_df.empty:
        return
    pivot = (
        monthly_df.pivot_table(index=COL_EXPERIMENT_ID, columns=COL_IMPLEMENTATION, values=COL_DURATION)
                  .sort_index()
    )
    pivot = _order_implementation_columns(pivot)
    fig, ax = plt.subplots(figsize=(10, 5))
    pivot.plot(kind="bar", ax=ax)
    ax.set_xlabel("identyfikator eksperymentu")
    ax.set_ylabel("czas wykonania [s]")
    ax.set_title("Czas wykonania eksperymentów - scenariusz miesięczny")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    _save_figure(fig, output_path)


def plot_total_penalty_monthly(monthly_df: pd.DataFrame, output_path: Path) -> None:
    """Kara calkowita najlepszego rozwiazania per eksperyment miesieczny."""
    if monthly_df.empty:
        return
    pivot = (
        monthly_df.pivot_table(index=COL_EXPERIMENT_ID, columns=COL_IMPLEMENTATION, values=COL_TOTAL_PENALTY)
                  .sort_index()
    )
    pivot = _order_implementation_columns(pivot)
    fig, ax = plt.subplots(figsize=(10, 5))
    pivot.plot(kind="bar", ax=ax)
    ax.set_xlabel("identyfikator eksperymentu")
    ax.set_ylabel("kara całkowita (im mniej, tym lepiej)")
    ax.set_title("Jakość rozwiązania - scenariusz miesięczny")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    _save_figure(fig, output_path)


def plot_rest_overhead_monthly(monthly_df: pd.DataFrame, output_path: Path) -> None:
    """Narzut REST liczony jako czas REST minus czas natywna per eksperyment.

    Wymaga, by ten sam identyfikator_eksperymentu wystapil dla obu
    implementacji, inaczej plik nie powstaje.
    """
    pivot = monthly_df.pivot_table(index=COL_EXPERIMENT_ID, columns=COL_IMPLEMENTATION, values=COL_DURATION)
    if not {"natywna", "REST"}.issubset(pivot.columns):
        return
    paired = pivot.dropna(subset=["natywna", "REST"]).copy()
    if paired.empty:
        return
    paired["narzut_sekundy"] = paired["REST"] - paired["natywna"]
    paired = paired.sort_index()

    fig, ax = plt.subplots(figsize=(10, 5))
    paired["narzut_sekundy"].plot(kind="bar", ax=ax, color="steelblue")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xlabel("identyfikator eksperymentu")
    ax.set_ylabel("narzut REST [s]")
    ax.set_title("Narzut komunikacyjny REST - scenariusz miesięczny")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    _save_figure(fig, output_path)


# ---------- 4-5, 7. Wplyw pojedynczego parametru (OFAT) ----------

def _plot_single_factor_impact(
    monthly_df: pd.DataFrame,
    output_path: Path,
    *,
    experiment_ids: list[str],
    factor_column: str,
    x_label: str,
    title: str,
) -> None:
    """Srednia kara calkowita w funkcji jednego parametru.

    Bierze pod uwage tylko eksperymenty z podanej grupy OFAT (filtr po
    identyfikator_eksperymentu), zeby nie mieszac grup badawczych.
    """
    subset = monthly_df[monthly_df[COL_EXPERIMENT_ID].isin(experiment_ids)]
    if subset.empty:
        return
    grouped = (
        subset.groupby([factor_column, COL_IMPLEMENTATION])[COL_TOTAL_PENALTY]
              .mean()
              .unstack()
    )
    grouped = _order_implementation_columns(grouped)
    fig, ax = plt.subplots(figsize=(8, 5))
    grouped.plot(kind="bar", ax=ax)
    ax.set_xlabel(x_label)
    ax.set_ylabel("średnia kara całkowita")
    ax.set_title(title)
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=0)
    _save_figure(fig, output_path)


def plot_population_size_impact(monthly_df: pd.DataFrame, output_path: Path) -> None:
    """Wplyw rozmiaru populacji na jakosc (grupa OFAT populacji)."""
    _plot_single_factor_impact(
        monthly_df, output_path,
        experiment_ids=POPULATION_OFAT_GROUP,
        factor_column=COL_POPULATION_SIZE,
        x_label="rozmiar populacji",
        title="Wpływ rozmiaru populacji na jakość rozwiązania - scenariusz miesięczny",
    )


def plot_generations_impact(monthly_df: pd.DataFrame, output_path: Path) -> None:
    """Wplyw liczby generacji na jakosc (grupa OFAT generacji)."""
    _plot_single_factor_impact(
        monthly_df, output_path,
        experiment_ids=GENERATIONS_OFAT_GROUP,
        factor_column=COL_GENERATIONS,
        x_label="liczba generacji",
        title="Wpływ liczby generacji na jakość rozwiązania - scenariusz miesięczny",
    )


def plot_mutation_rate_impact(monthly_df: pd.DataFrame, output_path: Path) -> None:
    """Wplyw wspolczynnika mutacji na jakosc (grupa OFAT mutacji)."""
    _plot_single_factor_impact(
        monthly_df, output_path,
        experiment_ids=MUTATION_OFAT_GROUP,
        factor_column=COL_MUTATION_RATE,
        x_label="współczynnik mutacji",
        title="Wpływ współczynnika mutacji na jakość rozwiązania - scenariusz miesięczny",
    )


# ---------- 8. Porownanie miedzyscenariuszowe ----------

def plot_scenario_quick_vs_monthly(df: pd.DataFrame, output_path: Path) -> None:
    """Sredni czas eksperymentu w rozbiciu na scenariusz i implementacje."""
    if df[COL_SCENARIO_NAME].nunique() < 2:
        return
    work = df.copy()
    work["scenario_label"] = work[COL_SCENARIO_NAME].map(SCENARIO_NAME_TO_LABEL).fillna(work[COL_SCENARIO_NAME])
    grouped = (
        work.groupby(["scenario_label", COL_IMPLEMENTATION])[COL_DURATION]
            .mean()
            .unstack()
    )
    row_order = [s for s in ["scenariusz domyślny", "scenariusz miesięczny"] if s in grouped.index]
    if row_order:
        grouped = grouped.reindex(row_order)
    grouped = _order_implementation_columns(grouped)

    fig, ax = plt.subplots(figsize=(9, 5))
    grouped.plot(kind="bar", ax=ax)
    ax.set_xlabel("scenariusz")
    ax.set_ylabel("średni czas eksperymentu [s]")
    ax.set_title("Porównanie czasu eksperymentu - scenariusz domyślny i miesięczny")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=15, ha="right")
    _save_figure(fig, output_path)


# ---------- Spinacz ----------

def generate_all_plots(
    results_dir: Path = DEFAULT_RESULTS_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> list[Path]:
    """Generuje komplet wykresow raportowych i zwraca liste zapisanych plikow."""
    df = load_results(results_dir)
    dag_runs_df = load_dag_runs(results_dir)
    monthly_df = df[df[COL_SCENARIO_NAME] == MONTHLY_SCENARIO_NAME].copy()
    suffix = MONTHLY_SCENARIO_NAME

    written: list[Path] = []

    def _emit(filename: str, render) -> None:
        output_path = output_dir / filename
        render(output_path)
        if output_path.exists():
            written.append(output_path)

    # 1. dag_runs.csv: czas calego DAG-a per scenariusz.
    _emit("dag_duration_native_vs_rest.png",
          lambda p: plot_dag_duration_by_scenario(dag_runs_df, p))

    # 2-7. scenariusz miesieczny.
    _emit(f"duration_native_vs_rest__{suffix}.png",
          lambda p: plot_duration_monthly(monthly_df, p))
    _emit(f"total_penalty_native_vs_rest__{suffix}.png",
          lambda p: plot_total_penalty_monthly(monthly_df, p))
    _emit(f"population_size_impact__{suffix}.png",
          lambda p: plot_population_size_impact(monthly_df, p))
    _emit(f"generations_impact__{suffix}.png",
          lambda p: plot_generations_impact(monthly_df, p))
    _emit(f"rest_overhead__{suffix}.png",
          lambda p: plot_rest_overhead_monthly(monthly_df, p))
    _emit(f"mutation_rate_impact__{suffix}.png",
          lambda p: plot_mutation_rate_impact(monthly_df, p))

    # 8. miedzyscenariuszowy.
    _emit("scenario_quick_vs_monthly.png",
          lambda p: plot_scenario_quick_vs_monthly(df, p))

    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    written = generate_all_plots(args.results_dir, args.output_dir)
    print(f"Zapisano {len(written)} wykresów w {args.output_dir}:")
    for path in written:
        print(f"  {path.name}")


if __name__ == "__main__":
    main()
