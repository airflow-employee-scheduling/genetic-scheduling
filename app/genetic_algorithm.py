"""Rdzen algorytmu genetycznego: selekcja turniejowa, krzyzowanie, mutacja, elityzm."""
import random
from typing import Any

from app.fitness import compute_penalty
from app.models import ExperimentConfig, FitnessResult, Schedule, Scenario
from app.schedule_generator import crossover, mutate, random_schedule


def _tournament_select(
    population: list[Schedule],
    fitnesses: list[FitnessResult],
    tournament_size: int,
    rng: random.Random,
) -> Schedule:
    """Selekcja turniejowa: losuje tournament_size osobnikow i zwraca najlepszego."""
    pool = rng.sample(range(len(population)), min(tournament_size, len(population)))
    winner_index = min(pool, key=lambda i: fitnesses[i].total_penalty)
    return population[winner_index]


def _copy_schedule(schedule: Schedule) -> Schedule:
    """Gleboka kopia grafiku, zeby mutacje nie modyfikowaly oryginalu."""
    return {slot: list(employees) for slot, employees in schedule.items()}


def run_ga(scenario: Scenario, config: ExperimentConfig) -> dict[str, Any]:
    """Uruchamia algorytm genetyczny i zwraca najlepsze znalezione rozwiazanie.

    Zwracany slownik zawiera: najlepszy grafik (best_schedule), jego rozbicie
    kar (best_fitness), numer generacji, w ktorej go znaleziono
    (best_generation), oraz historie najlepszej kary w kolejnych generacjach
    (history). Ziarno z config.seed zapewnia powtarzalnosc.
    """
    rng = random.Random(config.seed)

    # Populacja poczatkowa: losowe grafiki i ich oceny.
    population: list[Schedule] = [
        random_schedule(scenario, rng) for _ in range(config.population_size)
    ]
    fitnesses: list[FitnessResult] = [compute_penalty(ind, scenario) for ind in population]

    # Sledzenie najlepszego osobnika napotkanego do tej pory (best-so-far).
    best_index = min(range(len(population)), key=lambda i: fitnesses[i].total_penalty)
    best_schedule: Schedule = _copy_schedule(population[best_index])
    best_fitness: FitnessResult = fitnesses[best_index]
    best_generation = 0
    history: list[float] = [best_fitness.total_penalty]

    for generation in range(1, config.generations + 1):
        # Elityzm: przenies najlepsze N osobnikow bez zmian do nowej populacji.
        sorted_indices = sorted(range(len(population)), key=lambda i: fitnesses[i].total_penalty)
        elite_count = max(0, config.elitism_count)
        next_population: list[Schedule] = [
            _copy_schedule(population[i]) for i in sorted_indices[:elite_count]
        ]

        # Reszte populacji wypelnij potomkami: selekcja, krzyzowanie, mutacja.
        while len(next_population) < config.population_size:
            parent_a = _tournament_select(population, fitnesses, config.tournament_size, rng)
            parent_b = _tournament_select(population, fitnesses, config.tournament_size, rng)
            if rng.random() < config.crossover_rate:
                child = crossover(parent_a, parent_b, scenario, rng)
            else:
                child = _copy_schedule(parent_a)
            child = mutate(child, scenario, config.mutation_rate, rng)
            next_population.append(child)

        population = next_population[: config.population_size]
        fitnesses = [compute_penalty(ind, scenario) for ind in population]

        # Aktualizacja best-so-far, jesli biezaca generacja poprawila wynik.
        generation_best_index = min(
            range(len(population)), key=lambda i: fitnesses[i].total_penalty
        )
        if fitnesses[generation_best_index].total_penalty < best_fitness.total_penalty:
            best_schedule = _copy_schedule(population[generation_best_index])
            best_fitness = fitnesses[generation_best_index]
            best_generation = generation
        history.append(best_fitness.total_penalty)

    return {
        "best_schedule": best_schedule,
        "best_fitness": best_fitness,
        "best_generation": best_generation,
        "history": history,
    }
