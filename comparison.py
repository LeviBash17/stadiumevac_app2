from dataclasses import dataclass
from typing import Any, Dict, Optional

from evacuation import EvacuationSimulation, Exit, Layout
from scenarios import validate_scenario


@dataclass
class ScenarioRun:
    label: str
    seed: int
    total_time: Optional[float]
    time_50: Optional[float]
    time_90: Optional[float]
    evacuated_count: int
    unreachable_count: int
    blocked: bool


def run_saved_scenario(
    data: Dict[str, Any],
    label: str,
    shared_seed: Optional[int] = None,
    max_steps: int = 12000,
) -> ScenarioRun:
    scenario = validate_scenario(data)
    room = scenario["room"]
    crowd = scenario["crowd"]
    starting = crowd["starting_area"]
    walls = [
        (wall["x1_ft"], wall["y1_ft"], wall["x2_ft"], wall["y2_ft"])
        for wall in scenario["walls"]
    ]
    obstacles = [
        (rect["x1_ft"], rect["y1_ft"], rect["x2_ft"], rect["y2_ft"])
        for rect in scenario["obstacles"]
    ]
    exits = [
        Exit(exit["x1_ft"], exit["y1_ft"], exit["x2_ft"], exit["y2_ft"])
        for exit in scenario["exits"]
    ]
    layout = Layout(
        room["width_ft"],
        room["height_ft"],
        walls,
        obstacles,
        exits,
        (
            starting["x1_ft"],
            starting["y1_ft"],
            starting["x2_ft"],
            starting["y2_ft"],
        ),
    )
    seed = scenario["random_seed"] if shared_seed is None else shared_seed
    simulation = EvacuationSimulation(
        layout,
        crowd["size_people"],
        scenario["exit_width_ft"],
        scenario["walking_speed_ft_s"],
        seed,
    )
    result = simulation.result()
    for _ in range(max_steps):
        if result.blocked or result.total_time is not None:
            break
        result = simulation.step()

    return ScenarioRun(
        label=label,
        seed=seed,
        total_time=result.total_time,
        time_50=result.time_50,
        time_90=result.time_90,
        evacuated_count=result.evacuated_count,
        unreachable_count=result.unreachable_count,
        blocked=result.blocked,
    )


def absolute_difference(first: Optional[float], second: Optional[float]) -> Optional[float]:
    if first is None or second is None:
        return None
    return abs(first - second)


def longer_label(first: ScenarioRun, second: ScenarioRun) -> str:
    if first.total_time is None or second.total_time is None:
        return "Not available"
    if first.total_time == second.total_time:
        return "Equal"
    return first.label if first.total_time > second.total_time else second.label
