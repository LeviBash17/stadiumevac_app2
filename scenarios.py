import math
from typing import Any, Dict, List, Tuple


SCENARIO_FORMAT_VERSION = 1


class ScenarioError(ValueError):
    pass


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ScenarioError(f"{label} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ScenarioError(f"{label} must be a finite number")
    return number


def _required(mapping: Dict[str, Any], key: str, label: str) -> Any:
    if key not in mapping:
        raise ScenarioError(f"Missing required field: {label}")
    return mapping[key]


def _range_number(value: Any, minimum: float, maximum: float, label: str) -> float:
    number = _number(value, label)
    if not minimum <= number <= maximum:
        raise ScenarioError(
            f"{label} must be from {minimum:g} to {maximum:g}"
        )
    return number


def build_scenario(
    room_width: float,
    room_height: float,
    crowd_size: int,
    starting_rect: Tuple[float, float, float, float],
    exit_width: float,
    walking_speed: float,
    animation_speed: str,
    random_seed: int,
    walls: List[Tuple[float, float, float, float]],
    obstacles: List[Tuple[float, float, float, float]],
    exits: List[Any],
) -> Dict[str, Any]:
    return {
        "format_version": SCENARIO_FORMAT_VERSION,
        "room": {
            "width_ft": room_width,
            "height_ft": room_height,
        },
        "crowd": {
            "size_people": crowd_size,
            "starting_area": {
                "x1_ft": starting_rect[0],
                "y1_ft": starting_rect[1],
                "x2_ft": starting_rect[2],
                "y2_ft": starting_rect[3],
            },
        },
        "exit_width_ft": exit_width,
        "walking_speed_ft_s": walking_speed,
        "animation_speed": animation_speed,
        "random_seed": random_seed,
        "walls": [
            {"x1_ft": wall[0], "y1_ft": wall[1], "x2_ft": wall[2], "y2_ft": wall[3]}
            for wall in walls
        ],
        "obstacles": [
            {"x1_ft": rect[0], "y1_ft": rect[1], "x2_ft": rect[2], "y2_ft": rect[3]}
            for rect in obstacles
        ],
        "exits": [
            {"x1_ft": exit.x1, "y1_ft": exit.y1, "x2_ft": exit.x2, "y2_ft": exit.y2}
            for exit in exits
        ],
    }


def validate_scenario(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ScenarioError("Scenario JSON must contain an object at the top level")

    version = _required(data, "format_version", "format_version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise ScenarioError("format_version must be an integer")
    if version != SCENARIO_FORMAT_VERSION:
        raise ScenarioError(f"Unsupported scenario format version: {version}")

    room = _required(data, "room", "room")
    crowd = _required(data, "crowd", "crowd")
    if not isinstance(room, dict) or not isinstance(crowd, dict):
        raise ScenarioError("room and crowd must be objects")

    width = _range_number(
        _required(room, "width_ft", "room.width_ft"),
        20,
        300,
        "Room width (ft)",
    )
    height = _range_number(
        _required(room, "height_ft", "room.height_ft"),
        20,
        300,
        "Room height (ft)",
    )

    crowd_size_value = _required(crowd, "size_people", "crowd.size_people")
    if isinstance(crowd_size_value, bool) or not isinstance(crowd_size_value, int):
        raise ScenarioError("Crowd size (people) must be an integer")
    if not 100 <= crowd_size_value <= 2000:
        raise ScenarioError("Crowd size (people) must be from 100 to 2,000")

    starting = _required(crowd, "starting_area", "crowd.starting_area")
    if not isinstance(starting, dict):
        raise ScenarioError("crowd.starting_area must be an object")
    x1 = _range_number(
        _required(starting, "x1_ft", "crowd.starting_area.x1_ft"),
        0,
        width,
        "Starting-area x1 (ft)",
    )
    y1 = _range_number(
        _required(starting, "y1_ft", "crowd.starting_area.y1_ft"),
        0,
        height,
        "Starting-area y1 (ft)",
    )
    x2 = _range_number(
        _required(starting, "x2_ft", "crowd.starting_area.x2_ft"),
        0,
        width,
        "Starting-area x2 (ft)",
    )
    y2 = _range_number(
        _required(starting, "y2_ft", "crowd.starting_area.y2_ft"),
        0,
        height,
        "Starting-area y2 (ft)",
    )
    if x1 == x2 or y1 == y2:
        raise ScenarioError("Starting area must have a positive width and height")

    exit_width = _range_number(
        _required(data, "exit_width_ft", "exit_width_ft"),
        2,
        20,
        "Exit width (ft)",
    )
    walking_speed = _range_number(
        _required(data, "walking_speed_ft_s", "walking_speed_ft_s"),
        1,
        6,
        "Walking speed (ft/s)",
    )
    animation_speed = _required(data, "animation_speed", "animation_speed")
    if animation_speed not in ("0.5x", "1x", "2x"):
        raise ScenarioError("Animation speed must be 0.5x, 1x, or 2x")

    random_seed = _required(data, "random_seed", "random_seed")
    if isinstance(random_seed, bool) or not isinstance(random_seed, int):
        raise ScenarioError("Random seed must be an integer")

    walls_value = _required(data, "walls", "walls")
    obstacles_value = _required(data, "obstacles", "obstacles")
    exits_value = _required(data, "exits", "exits")
    if not isinstance(walls_value, list):
        raise ScenarioError("walls must be an array")
    if not isinstance(obstacles_value, list):
        raise ScenarioError("obstacles must be an array")
    if not isinstance(exits_value, list):
        raise ScenarioError("exits must be an array")

    walls = _validate_walls(walls_value, width, height)
    obstacles = _validate_rectangles(obstacles_value, width, height, "obstacles")
    exits = _validate_exits(exits_value, width, height, exit_width)

    return {
        "format_version": SCENARIO_FORMAT_VERSION,
        "room": {"width_ft": width, "height_ft": height},
        "crowd": {
            "size_people": crowd_size_value,
            "starting_area": {
                "x1_ft": min(x1, x2),
                "y1_ft": min(y1, y2),
                "x2_ft": max(x1, x2),
                "y2_ft": max(y1, y2),
            },
        },
        "exit_width_ft": exit_width,
        "walking_speed_ft_s": walking_speed,
        "animation_speed": animation_speed,
        "random_seed": random_seed,
        "walls": walls,
        "obstacles": obstacles,
        "exits": exits,
    }


def _validate_segment(record: Any, width: float, height: float, label: str) -> List[float]:
    if not isinstance(record, dict):
        raise ScenarioError(f"{label} entries must be objects")
    x1 = _range_number(_required(record, "x1_ft", f"{label}.x1_ft"), 0, width, f"{label} x1 (ft)")
    y1 = _range_number(_required(record, "y1_ft", f"{label}.y1_ft"), 0, height, f"{label} y1 (ft)")
    x2 = _range_number(_required(record, "x2_ft", f"{label}.x2_ft"), 0, width, f"{label} x2 (ft)")
    y2 = _range_number(_required(record, "y2_ft", f"{label}.y2_ft"), 0, height, f"{label} y2 (ft)")
    if math.hypot(x2 - x1, y2 - y1) <= 0.0:
        raise ScenarioError(f"{label} entry must have non-zero length")
    return [x1, y1, x2, y2]


def _validate_walls(records: List[Any], width: float, height: float) -> List[Dict[str, float]]:
    return [
        dict(zip(("x1_ft", "y1_ft", "x2_ft", "y2_ft"), _validate_segment(record, width, height, "Wall")))
        for record in records
    ]


def _validate_rectangles(records: List[Any], width: float, height: float, label: str) -> List[Dict[str, float]]:
    result = []
    for index, record in enumerate(records):
        values = _validate_segment(record, width, height, f"{label}[{index}]")
        x1, y1, x2, y2 = values
        if x1 == x2 or y1 == y2:
            raise ScenarioError(f"{label}[{index}] must have a positive width and height")
        result.append({
            "x1_ft": min(x1, x2),
            "y1_ft": min(y1, y2),
            "x2_ft": max(x1, x2),
            "y2_ft": max(y1, y2),
        })
    return result


def _validate_exits(records: List[Any], width: float, height: float, exit_width: float) -> List[Dict[str, float]]:
    result = []
    for index, record in enumerate(records):
        values = _validate_segment(record, width, height, f"Exit[{index}]")
        x1, y1, x2, y2 = values
        horizontal = abs(y1 - y2) <= 1e-9
        vertical = abs(x1 - x2) <= 1e-9
        if horizontal:
            if abs(y1) > 1e-9 and abs(y1 - height) > 1e-9:
                raise ScenarioError(f"Exit[{index}] must be placed on a room boundary")
            opening = abs(x2 - x1)
        elif vertical:
            if abs(x1) > 1e-9 and abs(x1 - width) > 1e-9:
                raise ScenarioError(f"Exit[{index}] must be placed on a room boundary")
            opening = abs(y2 - y1)
        else:
            raise ScenarioError(f"Exit[{index}] must be horizontal or vertical")
        if abs(opening - exit_width) > 1e-6:
            raise ScenarioError(
                f"Exit[{index}] opening must equal Exit width ({exit_width:g} ft)"
            )
        result.append({
            "x1_ft": x1,
            "y1_ft": y1,
            "x2_ft": x2,
            "y2_ft": y2,
        })
    return result
