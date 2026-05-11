"""Generuje wykresy porównawcze z plików w results/.

Użycie:
    python plots/generate_plots.py
    python plots/generate_plots.py --results-dir results --output-dir plots/output

Wykresy dzielą się na trzy warstwy:

1. **Per-scenariusz** (5 wykresów × liczba scenariuszy w danych) — z plików
   ``native_results.csv`` / ``rest_results.csv``. Filtrują po
   ``nazwa_scenariusza`` i nazywają pliki ``{plot}__{scenariusz}.png``, dzięki
   czemu nigdy nie mieszają wyników z dwóch różnych scenariuszy.

2. **Międzyscenariuszowe** (z plików per-eksperyment) — porównują
   ``szybki`` (domyślny) ze ``miesięcznym`` w jednej grafice.

3. **Per uruchomienie DAG-a** (z pliku ``dag_runs.csv``) — czas całego
   DAG-a oraz zależność czasu od liczby eksperymentów.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Callable, Iterable

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

DEFAULT_RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"

NATIVE_CSV = "native_results.csv"
REST_CSV = "rest_results.csv"
DAG_RUNS_CSV = "dag_runs.csv"

# Kolumny CSV per-eksperyment (patrz app/results_writer.py::CSV_FIELDNAMES).
COL_IMPLEMENTATION = "implementacja"
COL_EXPERIMENT_ID = "identyfikator_eksperymentu"
COL_SCENARIO_NAME = "nazwa_scenariusza"
COL_POPULATION_SIZE = "rozmiar_populacji"
COL_GENERATIONS = "liczba_generacji"
COL_DURATION = "czas_wykonania_sekundy"
COL_TOTAL_PENALTY = "kara_calkowita"
COL_STATUS = "status"

# Kolumny dag_runs.csv (patrz app/results_writer.py::DAG_RUNS_CSV_FIELDNAMES).
COL_DAG_RUN_ID = "identyfikator_uruchomienia"
COL_DAG_DURATION = "czas_calego_daga_sekundy"
COL_DAG_EXP_COUNT = "liczba_eksperymentow"
COL_DAG_SCENARIO_FILE = "plik_scenariusza"
COL_DAG_EXPERIMENTS_FILE = "plik_eksperymentow"

STATUS_SUCCESS = "sukces"


# ---------- Loadery ----------

def load_results(results_dir: Path) -> pd.DataFrame:
    """Łączy oba per-eksperyment CSV-ki w jeden DataFrame ze samymi sukcesami."""
    frames: list[pd.DataFrame] = []
    for filename in (NATIVE_CSV, REST_CSV):
        path = results_dir / filename
        if path.exists() and path.stat().st_size > 0:
            frames.append(pd.read_csv(path))
    if not frames:
        raise FileNotFoundError(
            f"Brak plików CSV w {results_dir}. "
            f"Uruchom najpierw DAG-i Airflow, żeby powstały {NATIVE_CSV} i {REST_CSV}."
        )
    combined = pd.concat(frames, ignore_index=True)
    return combined[combined[COL_STATUS] == STATUS_SUCCESS].copy()


def load_dag_runs(results_dir: Path) -> pd.DataFrame:
    """Wczytuje ``results/dag_runs.csv``. Zwraca pusty DataFrame, jeśli pliku nie ma."""
    path = results_dir / DAG_RUNS_CSV
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path)


def _save_figure(fig: plt.Figure, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=120)
    plt.close(fig)


def _safe_label(scenario_name: str) -> str:
    """Zwraca scenariusz w formie bezpiecznej dla nazw plików (ASCII już jest)."""
    return scenario_name.replace("/", "_").replace("\\", "_").replace(" ", "_")


# ---------- 5 wykresów per-scenariusz ----------

def plot_duration_native_vs_rest(df: pd.DataFrame, output_path: Path, *, scenario_label: str) -> None:
    pivot = (
        df.pivot_table(index=COL_EXPERIMENT_ID, columns=COL_IMPLEMENTATION, values=COL_DURATION)
          .sort_index()
    )
    fig, ax = plt.subplots(figsize=(10, 5))
    pivot.plot(kind="bar", ax=ax)
    ax.set_xlabel("identyfikator eksperymentu")
    ax.set_ylabel("czas wykonania [s]")
    ax.set_title(f"Czas wykonania eksperymentu — implementacja natywna vs REST\nscenariusz: {scenario_label}")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    _save_figure(fig, output_path)


def plot_total_penalty_native_vs_rest(df: pd.DataFrame, output_path: Path, *, scenario_label: str) -> None:
    pivot = (
        df.pivot_table(index=COL_EXPERIMENT_ID, columns=COL_IMPLEMENTATION, values=COL_TOTAL_PENALTY)
          .sort_index()
    )
    fig, ax = plt.subplots(figsize=(10, 5))
    pivot.plot(kind="bar", ax=ax)
    ax.set_xlabel("identyfikator eksperymentu")
    ax.set_ylabel("kara całkowita (im mniej, tym lepiej)")
    ax.set_title(f"Jakość najlepszego rozwiązania — implementacja natywna vs REST\nscenariusz: {scenario_label}")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    _save_figure(fig, output_path)


def plot_population_size_impact(df: pd.DataFrame, output_path: Path, *, scenario_label: str) -> None:
    grouped = (
        df.groupby([COL_POPULATION_SIZE, COL_IMPLEMENTATION])[COL_TOTAL_PENALTY]
          .mean()
          .unstack()
    )
    fig, ax = plt.subplots(figsize=(8, 5))
    grouped.plot(kind="bar", ax=ax)
    ax.set_xlabel("rozmiar populacji")
    ax.set_ylabel("średnia kara całkowita")
    ax.set_title(f"Wpływ rozmiaru populacji na jakość rozwiązania\nscenariusz: {scenario_label}")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=0)
    _save_figure(fig, output_path)


def plot_generations_impact(df: pd.DataFrame, output_path: Path, *, scenario_label: str) -> None:
    grouped = (
        df.groupby([COL_GENERATIONS, COL_IMPLEMENTATION])[COL_TOTAL_PENALTY]
          .mean()
          .unstack()
    )
    fig, ax = plt.subplots(figsize=(8, 5))
    grouped.plot(kind="bar", ax=ax)
    ax.set_xlabel("liczba generacji")
    ax.set_ylabel("średnia kara całkowita")
    ax.set_title(f"Wpływ liczby generacji na jakość rozwiązania\nscenariusz: {scenario_label}")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=0)
    _save_figure(fig, output_path)


def plot_rest_overhead(df: pd.DataFrame, output_path: Path, *, scenario_label: str) -> None:
    """Narzut REST = czas_REST − czas_natywna per sparowane experiment_id."""
    pivot = df.pivot_table(index=COL_EXPERIMENT_ID, columns=COL_IMPLEMENTATION, values=COL_DURATION)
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
    ax.set_ylabel("narzut REST [s]  (REST − natywna)")
    ax.set_title(f"Narzut komunikacyjny REST względem implementacji natywnej\nscenariusz: {scenario_label}")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    _save_figure(fig, output_path)


PER_SCENARIO_PLOTS: list[tuple[str, Callable]] = [
    ("duration_native_vs_rest", plot_duration_native_vs_rest),
    ("total_penalty_native_vs_rest", plot_total_penalty_native_vs_rest),
    ("population_size_impact", plot_population_size_impact),
    ("generations_impact", plot_generations_impact),
    ("rest_overhead", plot_rest_overhead),
]


# ---------- Wykresy międzyscenariuszowe ----------

def plot_scenario_quick_vs_monthly(df: pd.DataFrame, output_path: Path) -> None:
    """Średni czas pojedynczego eksperymentu w rozbiciu na scenariusz × implementację."""
    if df[COL_SCENARIO_NAME].nunique() < 2:
        return
    grouped = (
        df.groupby([COL_SCENARIO_NAME, COL_IMPLEMENTATION])[COL_DURATION]
          .mean()
          .unstack()
    )
    fig, ax = plt.subplots(figsize=(9, 5))
    grouped.plot(kind="bar", ax=ax)
    ax.set_xlabel("scenariusz")
    ax.set_ylabel("średni czas eksperymentu [s]")
    ax.set_title("Porównanie czasu eksperymentu: scenariusz szybki vs miesięczny")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=15, ha="right")
    _save_figure(fig, output_path)


def plot_monthly_avg_experiment_time(df: pd.DataFrame, output_path: Path) -> None:
    """Średni czas eksperymentu dla scenariusza miesięcznego per implementacja."""
    monthly = df[df[COL_SCENARIO_NAME].str.contains("miesieczny", case=False, na=False)]
    if monthly.empty:
        return
    avg = monthly.groupby(COL_IMPLEMENTATION)[COL_DURATION].mean()
    fig, ax = plt.subplots(figsize=(6, 5))
    avg.plot(kind="bar", ax=ax, color=["#1f77b4", "#ff7f0e"][: len(avg)])
    ax.set_xlabel("implementacja")
    ax.set_ylabel("średni czas eksperymentu [s]")
    ax.set_title("Średni czas pojedynczego eksperymentu (scenariusz miesięczny)")
    plt.setp(ax.get_xticklabels(), rotation=0)
    _save_figure(fig, output_path)


# ---------- Wykresy z dag_runs.csv ----------

def plot_dag_duration_native_vs_rest(dag_runs_df: pd.DataFrame, output_path: Path) -> None:
    if dag_runs_df.empty or COL_DAG_DURATION not in dag_runs_df.columns:
        return
    pivot = dag_runs_df.pivot_table(
        index=COL_DAG_RUN_ID, columns=COL_IMPLEMENTATION, values=COL_DAG_DURATION, aggfunc="last"
    ).sort_index()
    if pivot.empty:
        return
    fig, ax = plt.subplots(figsize=(10, 5))
    pivot.plot(kind="bar", ax=ax)
    ax.set_xlabel("identyfikator uruchomienia DAG-a")
    ax.set_ylabel("czas całego DAG-a [s]")
    ax.set_title("Czas wykonania całego DAG-a — natywna vs REST")
    ax.legend(title="implementacja")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    _save_figure(fig, output_path)


def plot_dag_duration_vs_experiment_count(dag_runs_df: pd.DataFrame, output_path: Path) -> None:
    if dag_runs_df.empty or COL_DAG_DURATION not in dag_runs_df.columns:
        return
    fig, ax = plt.subplots(figsize=(8, 5))
    for impl, group in dag_runs_df.groupby(COL_IMPLEMENTATION):
        ax.scatter(group[COL_DAG_EXP_COUNT], group[COL_DAG_DURATION], label=impl, s=60)
    ax.set_xlabel("liczba eksperymentów w DAG-u")
    ax.set_ylabel("czas całego DAG-a [s]")
    ax.set_title("Skalowanie czasu DAG-a względem liczby eksperymentów")
    ax.legend(title="implementacja")
    ax.grid(alpha=0.3)
    _save_figure(fig, output_path)


# ---------- Spinacz: generuj wszystko ----------

def generate_all_plots(
    results_dir: Path = DEFAULT_RESULTS_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> list[Path]:
    df = load_results(results_dir)
    dag_runs_df = load_dag_runs(results_dir)
    written: list[Path] = []

    # 1) Per-scenariusz: 5 wykresów × każdy scenariusz w danych
    scenario_names = sorted(df[COL_SCENARIO_NAME].dropna().unique())
    for scenario_name in scenario_names:
        scenario_df = df[df[COL_SCENARIO_NAME] == scenario_name].copy()
        suffix = _safe_label(scenario_name)
        for plot_name, plot_fn in PER_SCENARIO_PLOTS:
            output_path = output_dir / f"{plot_name}__{suffix}.png"
            plot_fn(scenario_df, output_path, scenario_label=scenario_name)
            if output_path.exists():
                written.append(output_path)

    # 2) Międzyscenariuszowe (z per-eksperyment CSV-ek)
    cross_plots: list[tuple[str, Callable[[pd.DataFrame, Path], None]]] = [
        ("scenario_quick_vs_monthly", plot_scenario_quick_vs_monthly),
        ("monthly_avg_experiment_time", plot_monthly_avg_experiment_time),
    ]
    for plot_name, plot_fn in cross_plots:
        output_path = output_dir / f"{plot_name}.png"
        plot_fn(df, output_path)
        if output_path.exists():
            written.append(output_path)

    # 3) Z dag_runs.csv
    dag_plots: list[tuple[str, Callable[[pd.DataFrame, Path], None]]] = [
        ("dag_duration_native_vs_rest", plot_dag_duration_native_vs_rest),
        ("dag_duration_vs_experiment_count", plot_dag_duration_vs_experiment_count),
    ]
    for plot_name, plot_fn in dag_plots:
        output_path = output_dir / f"{plot_name}.png"
        plot_fn(dag_runs_df, output_path)
        if output_path.exists():
            written.append(output_path)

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
