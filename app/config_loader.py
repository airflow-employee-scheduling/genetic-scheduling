"""Load scenarios and experiment lists from JSON files."""
import json
from dataclasses import fields
from pathlib import Path

from app.models import Employee, ExperimentBatch, ExperimentConfig, Scenario


def load_scenario(path: str | Path) -> Scenario:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Scenario file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))

    for key in ("name", "days", "shifts", "required_staff", "max_shifts_per_day", "employees"):
        if key not in data:
            raise ValueError(f"Scenario JSON missing required key: {key!r}")

    days = list(data["days"])
    shifts = list(data["shifts"])
    all_slots = {(d, s) for d in days for s in shifts}

    employees: list[Employee] = []
    for raw in data["employees"]:
        avail_raw = raw.get("availability", "all")
        if avail_raw == "all":
            avail = set(all_slots)
        else:
            avail = {(d, s) for d, s in avail_raw}
        prefs = {(d, s) for d, s in raw.get("preferences", [])}
        employees.append(Employee(
            id=raw["id"],
            name=raw.get("name", raw["id"]),
            available_slots=avail,
            max_shifts=raw.get("max_shifts"),
            preferences=prefs,
        ))

    return Scenario(
        name=data["name"],
        days=days,
        shifts=shifts,
        required_staff=int(data["required_staff"]),
        max_shifts_per_day=int(data["max_shifts_per_day"]),
        employees=employees,
        weights=dict(data.get("weights", {})),
        required_staff_per_shift={
            shift: int(count)
            for shift, count in data.get("required_staff_per_shift", {}).items()
        },
    )


def load_experiments(path: str | Path) -> ExperimentBatch:
    """Load a batch of experiment configs from a JSON file.

    File structure::

        {
          "scenario_file": "default_scenario.json",
          "experiments": [{experiment_id, population_size, ...}, ...]
        }

    ``scenario_name`` is set to ``""`` in each ExperimentConfig and is expected
    to be filled by the caller after loading the actual Scenario (so that the
    CSV row records the scenario's own ``name`` field rather than the filename).
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Experiments file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))

    for key in ("scenario_file", "experiments"):
        if key not in data:
            raise ValueError(f"Experiments JSON missing required key: {key!r}")

    allowed_fields = {f.name for f in fields(ExperimentConfig)}
    experiments: list[ExperimentConfig] = []
    for raw_config in data["experiments"]:
        kwargs = {k: v for k, v in raw_config.items() if k in allowed_fields}
        kwargs.setdefault("scenario_name", "")
        experiments.append(ExperimentConfig(**kwargs))

    return ExperimentBatch(scenario_file=data["scenario_file"], experiments=experiments)
