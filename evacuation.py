from __future__ import absolute_import

from collections import deque
import math
import random
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple


Point = Tuple[float, float]
Rect = Tuple[float, float, float, float]
Wall = Tuple[float, float, float, float]


@dataclass
class Exit:
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass
class Person:
    id: int
    x: float
    y: float
    exit_id: int = -1
    queued: bool = False
    evacuated: bool = False
    arrival_time: float = -1.0


@dataclass
class Layout:
    width: float
    height: float
    walls: List[Wall]
    obstacles: List[Rect]
    exits: List[Exit]
    starting_rect: Rect


@dataclass
class EvacuationResult:
    total_time: Optional[float]
    time_50: Optional[float]
    time_90: Optional[float]
    evacuated_count: int
    unreachable_count: int
    exit_events: List[Tuple[float, int]]
    remaining_at_one_second: List[Tuple[float, int]]
    blocked: bool = False


def point_segment_distance(point: Point, segment: Wall) -> float:
    px, py = point
    x1, y1, x2, y2 = segment
    dx = x2 - x1
    dy = y2 - y1
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / length_sq
    t = max(0.0, min(1.0, t))
    cx = x1 + t * dx
    cy = y1 + t * dy
    return math.hypot(px - cx, py - cy)


def point_in_rect(point: Point, rect: Rect, inset: float = 0.0) -> bool:
    x, y = point
    x1, y1, x2, y2 = rect
    left, right = sorted((x1, x2))
    bottom, top = sorted((y1, y2))
    return left - inset <= x <= right + inset and bottom - inset <= y <= top + inset


def segment_hits_rect(x1: float, y1: float, x2: float, y2: float, rect: Rect) -> bool:
    left, bottom, right, top = (
        min(rect[0], rect[2]),
        min(rect[1], rect[3]),
        max(rect[0], rect[2]),
        max(rect[1], rect[3]),
    )
    if point_in_rect((x1, y1), (left, bottom, right, top)) or point_in_rect(
        (x2, y2), (left, bottom, right, top)
    ):
        return True
    if y1 == y2:
        y = y1
        if min(y1, y2) <= y <= max(y1, y2) and bottom <= y <= top:
            return min(x1, x2) <= right and max(x1, x2) >= left
    if x1 == x2:
        x = x1
        if left <= x <= right:
            return min(y1, y2) <= top and max(y1, y2) >= bottom
    edges = (
        (left, bottom, right, bottom),
        (right, bottom, right, top),
        (right, top, left, top),
        (left, top, left, bottom),
    )
    for edge in edges:
        if segments_intersect((x1, y1, x2, y2), edge):
            return True
    return False


def segments_intersect(a: Wall, b: Wall) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b

    def cross(px: float, py: float, qx: float, qy: float, rx: float, ry: float) -> float:
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)

    c1 = cross(ax1, ay1, ax2, ay2, bx1, by1)
    c2 = cross(ax1, ay1, ax2, ay2, bx2, by2)
    c3 = cross(bx1, by1, bx2, by2, ax1, ay1)
    c4 = cross(bx1, by1, bx2, by2, ax2, ay2)
    if ((c1 > 0 and c2 < 0) or (c1 < 0 and c2 > 0)) and (
        (c3 > 0 and c4 < 0) or (c3 < 0 and c4 > 0)
    ):
        return True
    eps = 1e-9
    if abs(c1) <= eps and segment_on_line((bx1, by1), a):
        return True
    if abs(c2) <= eps and segment_on_line((bx2, by2), a):
        return True
    if abs(c3) <= eps and segment_on_line((ax1, ay1), b):
        return True
    if abs(c4) <= eps and segment_on_line((ax2, ay2), b):
        return True
    return False


def segment_on_line(point: Point, segment: Wall) -> bool:
    px, py = point
    x1, y1, x2, y2 = segment
    left, right = sorted((x1, x2))
    bottom, top = sorted((y1, y2))
    return left - 1e-9 <= px <= right + 1e-9 and bottom - 1e-9 <= py <= top + 1e-9


class EvacuationSimulation:
    def __init__(
        self,
        layout: Layout,
        crowd_size: int,
        exit_width: float,
        walking_speed: float,
        seed: int = 42,
    ) -> None:
        self.layout = layout
        self.crowd_size = crowd_size
        self.exit_width = exit_width
        self.walking_speed = walking_speed
        self.seed = seed
        self.time = 0.0
        self.people: List[Person] = []
        self.exit_credits = [0.0 for _ in layout.exits]
        self.queues: List[List[int]] = [[] for _ in layout.exits]
        self.exit_events: List[Tuple[float, int]] = []
        self.remaining_at_one_second: List[Tuple[float, int]] = [
            (0.0, crowd_size)
        ]
        self.last_recorded_second = 0
        self.time_50: Optional[float] = None
        self.time_90: Optional[float] = None
        self.blocked = False
        self.unreachable_count = 0
        self.running = False
        self.paused = False
        self.spatial_people: List[Person] = []

        self.cols = max(1, int(math.ceil(layout.width)))
        self.rows = max(1, int(math.ceil(layout.height)))
        self.blocked_cells = [[False for _ in range(self.cols)] for _ in range(self.rows)]
        self.distance_maps: List[List[List[Optional[int]]]] = []

        self._build_grid()
        self._generate_people()
        self._check_reachability()

    def _build_grid(self) -> None:
        radius = 0.4
        for row in range(self.rows):
            cy = row + 0.5
            for col in range(self.cols):
                cx = col + 0.5
                blocked = False
                for wall in self.layout.walls:
                    if point_segment_distance((cx, cy), wall) < radius:
                        blocked = True
                        break
                if not blocked:
                    for obstacle in self.layout.obstacles:
                        left, bottom, right, top = (
                            min(obstacle[0], obstacle[2]) - radius,
                            min(obstacle[1], obstacle[3]) - radius,
                            max(obstacle[0], obstacle[2]) + radius,
                            max(obstacle[1], obstacle[3]) + radius,
                        )
                        if left <= cx <= right and bottom <= cy <= top:
                            blocked = True
                            break
                self.blocked_cells[row][col] = blocked

        for exit in self.layout.exits:
            distances = [[None for _ in range(self.cols)] for _ in range(self.rows)]
            queue = deque()
            for row in range(self.rows):
                for col in range(self.cols):
                    cx = col + 0.5
                    cy = row + 0.5
                    if not self.blocked_cells[row][col]:
                        distance = point_segment_distance(
                            (cx, cy), (exit.x1, exit.y1, exit.x2, exit.y2)
                        )
                        if distance <= 0.75:
                            distances[row][col] = 0
                            queue.append((col, row))
            while queue:
                col, row = queue.popleft()
                next_distance = distances[row][col]
                if next_distance is None:
                    continue
                for dc, dr in (
                    (1, 0),
                    (-1, 0),
                    (0, 1),
                    (0, -1),
                    (1, 1),
                    (1, -1),
                    (-1, 1),
                    (-1, -1),
                ):
                    nc = col + dc
                    nr = row + dr
                    if 0 <= nc < self.cols and 0 <= nr < self.rows:
                        if not self.blocked_cells[nr][nc]:
                            candidate = next_distance + 1
                            if distances[nr][nc] is None or candidate < distances[nr][nc]:
                                distances[nr][nc] = candidate
                                queue.append((nc, nr))
            self.distance_maps.append(distances)

    def _generate_people(self) -> None:
        rng = random.Random(self.seed)
        left, bottom, right, top = (
            min(self.layout.starting_rect[0], self.layout.starting_rect[2]),
            min(self.layout.starting_rect[1], self.layout.starting_rect[3]),
            max(self.layout.starting_rect[0], self.layout.starting_rect[2]),
            max(self.layout.starting_rect[1], self.layout.starting_rect[3]),
        )
        left = max(0.4, left)
        bottom = max(0.4, bottom)
        right = min(self.layout.width - 0.4, right)
        top = min(self.layout.height - 0.4, top)

        people: List[Person] = []
        for person_id in range(self.crowd_size):
            for _ in range(10000):
                x = rng.uniform(left, right)
                y = rng.uniform(bottom, top)
                if not self._point_intersects_blocker(x, y, 0.4):
                    if all(math.hypot(x - p.x, y - p.y) >= 0.8 for p in people):
                        people.append(Person(person_id, x, y))
                        break
            if len(people) <= person_id:
                raise RuntimeError("Could not place all people without overlap")
        self.people = people

    def _check_reachability(self) -> None:
        if not self.layout.exits:
            self.blocked = True
            self.unreachable_count = len(self.people)
            return

        unreachable = 0
        for person in self.people:
            col = max(0, min(self.cols - 1, int(person.x)))
            row = max(0, min(self.rows - 1, int(person.y)))
            if self.blocked_cells[row][col]:
                unreachable += 1
                continue
            best_exit = -1
            best_distance = None
            for exit_id, distances in enumerate(self.distance_maps):
                distance = distances[row][col]
                if distance is not None and (best_distance is None or distance < best_distance):
                    best_distance = distance
                    best_exit = exit_id
            if best_exit < 0:
                unreachable += 1
            else:
                person.exit_id = best_exit

        self.unreachable_count = unreachable
        self.blocked = unreachable > 0

    def _point_intersects_blocker(self, x: float, y: float, radius: float) -> bool:
        if x - radius < 0 or y - radius < 0:
            return True
        if x + radius > self.layout.width or y + radius > self.layout.height:
            return True
        for wall in self.layout.walls:
            if point_segment_distance((x, y), wall) < radius:
                return True
        for obstacle in self.layout.obstacles:
            left, bottom, right, top = (
                min(obstacle[0], obstacle[2]),
                min(obstacle[1], obstacle[3]),
                max(obstacle[0], obstacle[2]),
                max(obstacle[1], obstacle[3]),
            )
            closest_x = max(left, min(x, right))
            closest_y = max(bottom, min(y, top))
            if math.hypot(x - closest_x, y - closest_y) < radius:
                return True
        return False

    def _segment_intersects_blocker(self, x1: float, y1: float, x2: float, y2: float) -> bool:
        radius = 0.4
        inside_exit_opening = False
        for exit in self.layout.exits:
            if point_segment_distance((x2, y2), (exit.x1, exit.y1, exit.x2, exit.y2)) <= 1.0:
                inside_exit_opening = True
                break
        if not inside_exit_opening:
            if x2 - radius < 0 or y2 - radius < 0:
                return True
            if x2 + radius > self.layout.width or y2 + radius > self.layout.height:
                return True
        for wall in self.layout.walls:
            if point_segment_distance((x2, y2), wall) < 0.4:
                return True
            if segments_intersect((x1, y1, x2, y2), wall):
                return True
        for obstacle in self.layout.obstacles:
            if segment_hits_rect(x1, y1, x2, y2, obstacle):
                return True
        return False

    def _distance_at_exit(self, person: Person) -> float:
        if person.exit_id < 0:
            return math.inf
        exit = self.layout.exits[person.exit_id]
        return point_segment_distance((person.x, person.y), (exit.x1, exit.y1, exit.x2, exit.y2))

    def _move_person(self, person: Person) -> None:
        if person.exit_id < 0:
            return
        if self._distance_at_exit(person) <= 1.0:
            person.queued = True
            if person.id not in self.queues[person.exit_id]:
                person.arrival_time = self.time
                self.queues[person.exit_id].append(person.id)
            return

        col = max(0, min(self.cols - 1, int(person.x)))
        row = max(0, min(self.rows - 1, int(person.y)))
        distances = self.distance_maps[person.exit_id]
        current = distances[row][col]
        if current is None:
            return

        target = None
        target_distance = current
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nc = col + dc
            nr = row + dr
            if 0 <= nc < self.cols and 0 <= nr < self.rows:
                if not self.blocked_cells[nr][nc]:
                    neighbor = distances[nr][nc]
                    if neighbor is not None and neighbor <= target_distance:
                        target_distance = neighbor
                        target = (nc + 0.5, nr + 0.5)
        if target is None:
            exit = self.layout.exits[person.exit_id]
            dx_segment = exit.x2 - exit.x1
            dy_segment = exit.y2 - exit.y1
            length_sq = dx_segment * dx_segment + dy_segment * dy_segment
            if length_sq == 0:
                return
            px = person.x - exit.x1
            py = person.y - exit.y1
            parameter = (px * dx_segment + py * dy_segment) / length_sq
            parameter = max(0.0, min(1.0, parameter))
            target = (
                exit.x1 + parameter * dx_segment,
                exit.y1 + parameter * dy_segment,
            )

        density = self._local_density(person)
        speed = self.walking_speed * max(0.2, 1.0 - density / 5.0)
        dx = target[0] - person.x
        dy = target[1] - person.y
        target_distance = math.hypot(dx, dy)
        if target_distance <= 1e-9:
            return
        movement = min(speed * 0.1, target_distance)
        nx = person.x + dx / target_distance * movement
        ny = person.y + dy / target_distance * movement
        if self._segment_intersects_blocker(person.x, person.y, nx, ny):
            exit = self.layout.exits[person.exit_id]
            direct_x = (exit.x1 + exit.x2) / 2.0
            direct_y = (exit.y1 + exit.y2) / 2.0
            direct_dx = direct_x - person.x
            direct_dy = direct_y - person.y
            direct_distance = math.hypot(direct_dx, direct_dy)
            if direct_distance <= 1e-9:
                return
            direct_movement = min(speed * 0.1, direct_distance)
            nx = person.x + direct_dx / direct_distance * direct_movement
            ny = person.y + direct_dy / direct_distance * direct_movement
        if self._overlaps_person(nx, ny, person.id):
            exit = self.layout.exits[person.exit_id]
            direct_x = (exit.x1 + exit.x2) / 2.0
            direct_y = (exit.y1 + exit.y2) / 2.0
            direct_dx = direct_x - person.x
            direct_dy = direct_y - person.y
            direct_distance = math.hypot(direct_dx, direct_dy)
            if direct_distance <= 1e-9:
                return
            direct_movement = min(speed * 0.1, direct_distance)
            candidate_x = person.x + direct_dx / direct_distance * direct_movement
            candidate_y = person.y + direct_dy / direct_distance * direct_movement
            if self._segment_intersects_blocker(person.x, person.y, candidate_x, candidate_y):
                return
            if self._overlaps_person(candidate_x, candidate_y, person.id):
                return
            nx = candidate_x
            ny = candidate_y
        person.x = nx
        person.y = ny

    def _overlaps_person(self, x: float, y: float, excluding_id: int) -> bool:
        for exit in self.layout.exits:
            if abs(exit.y1 - exit.y2) < 1e-9:
                if abs(y - exit.y1) <= 1.5 and min(exit.x1, exit.x2) - 1.5 <= x <= max(exit.x1, exit.x2) + 1.5:
                    return False
            if abs(exit.x1 - exit.x2) < 1e-9:
                if abs(x - exit.x1) <= 1.5 and min(exit.y1, exit.y2) - 1.5 <= y <= max(exit.y1, exit.y2) + 1.5:
                    return False
        cell_x = int(math.floor(x / 0.8))
        cell_y = int(math.floor(y / 0.8))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                key = (cell_x + dx, cell_y + dy)
                for other in getattr(self, "_overlap_grid", {}).get(key, []):
                    if other.id == excluding_id or other.evacuated or other.queued:
                        continue
                    if math.hypot(x - other.x, y - other.y) < 0.8:
                        return True
        return False

    def _build_spatial_grids(self) -> None:
        overlap_grid = {}
        density_grid = {}
        radius_ft = 2.0 / 0.3048
        for person in self.people:
            if person.evacuated:
                continue
            overlap_key = (
                int(math.floor(person.x / 0.8)),
                int(math.floor(person.y / 0.8)),
            )
            overlap_grid.setdefault(overlap_key, []).append(person)
            density_key = (
                int(math.floor(person.x / radius_ft)),
                int(math.floor(person.y / radius_ft)),
            )
            density_grid.setdefault(density_key, []).append(person)
        self._overlap_grid = overlap_grid
        self._density_grid = density_grid

    def _local_density(self, person: Person) -> float:
        radius_m = 2.0
        radius_ft = radius_m / 0.3048
        count = 0
        cell_x = int(math.floor(person.x / radius_ft))
        cell_y = int(math.floor(person.y / radius_ft))
        neighbors = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                neighbors.extend(
                    getattr(self, "_density_grid", {}).get((cell_x + dx, cell_y + dy), [])
                )
        for other in neighbors:
            if other.id == person.id or other.evacuated:
                continue
            if math.hypot(person.x - other.x, person.y - other.y) <= radius_ft:
                count += 1
        area_m2 = math.pi * radius_m * radius_m
        return count / area_m2

    def step(self) -> EvacuationResult:
        if self.blocked:
            return self.result()
        if all(person.evacuated for person in self.people):
            return self.result()

        self.time += 0.1
        self._build_spatial_grids()
        for person in sorted(self.people, key=lambda item: item.id):
            if person.evacuated:
                continue
            if not person.queued:
                self._move_person(person)

        for exit_id, exit in enumerate(self.layout.exits):
            capacity = 24.0 * self.exit_width / 60.0
            self.exit_credits[exit_id] += capacity * 0.1
            while self.exit_credits[exit_id] >= 1.0 and self.queues[exit_id]:
                person_id = self.queues[exit_id].pop(0)
                person = self.people[person_id]
                person.evacuated = True
                self.exit_credits[exit_id] -= 1.0
                self.exit_events.append((round(self.time, 10), exit_id))

        evacuated_count = sum(1 for person in self.people if person.evacuated)
        remaining = self.crowd_size - evacuated_count
        if int(self.time) > self.last_recorded_second:
            for second in range(self.last_recorded_second + 1, int(self.time) + 1):
                self.remaining_at_one_second.append((float(second), remaining))
                self.last_recorded_second = second

        if evacuated_count == self.crowd_size:
            total = round(self.time, 10)
            if not self.remaining_at_one_second or self.remaining_at_one_second[-1][1] != 0:
                self.remaining_at_one_second.append((total, 0))
            elif self.remaining_at_one_second[-1][0] != total:
                self.remaining_at_one_second.append((total, 0))
            self.remaining_at_one_second = sorted(set(self.remaining_at_one_second))

        self._calculate_milestones()
        return self.result()

    def _calculate_milestones(self) -> None:
        if self.crowd_size == 0:
            self.time_50 = 0.0
            self.time_90 = 0.0
            return

        cumulative = 0
        previous_remaining = self.crowd_size
        previous_time = 0.0
        for event_time, _ in sorted(self.exit_events):
            cumulative += 1
            remaining = self.crowd_size - cumulative
            if self.time_50 is None and remaining <= self.crowd_size * 0.5:
                threshold = self.crowd_size * 0.5
                if previous_remaining == remaining:
                    self.time_50 = event_time
                else:
                    fraction = (previous_remaining - threshold) / (
                        previous_remaining - remaining
                    )
                    fraction = max(0.0, min(1.0, fraction))
                    self.time_50 = round(
                        previous_time + fraction * (event_time - previous_time), 10
                    )
            if self.time_90 is None and remaining <= self.crowd_size * 0.1:
                threshold = self.crowd_size * 0.1
                if previous_remaining == remaining:
                    self.time_90 = event_time
                else:
                    fraction = (previous_remaining - threshold) / (
                        previous_remaining - remaining
                    )
                    fraction = max(0.0, min(1.0, fraction))
                    self.time_90 = round(
                        previous_time + fraction * (event_time - previous_time), 10
                    )
            previous_remaining = remaining
            previous_time = event_time

    def result(self) -> EvacuationResult:
        evacuated_count = sum(1 for person in self.people if person.evacuated)
        if self.blocked:
            return EvacuationResult(
                None,
                None,
                None,
                evacuated_count,
                self.unreachable_count,
                list(self.exit_events),
                list(self.remaining_at_one_second),
                True,
            )
        if evacuated_count == self.crowd_size and self.crowd_size > 0:
            total = round(self.time, 10)
        else:
            total = None
        return EvacuationResult(
            total,
            self.time_50,
            self.time_90,
            evacuated_count,
            self.unreachable_count,
            list(self.exit_events),
            list(self.remaining_at_one_second),
            False,
        )
