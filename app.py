from __future__ import absolute_import

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import math
import time
import json
import os

from evacuation import EvacuationSimulation, Layout, Exit, Rect, Wall
from scenarios import (
    ScenarioError,
    build_scenario,
    validate_scenario,
)
from comparison import (
    absolute_difference,
    longer_label,
    run_saved_scenario,
)


SAMPLE_SEED = 42


class StadiumEvacuationApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Stadium Evacuation App")
        self.root.geometry("1280x820")
        self.root.minsize(1000, 700)

        self.walls: list[Wall] = []
        self.obstacles: list[Rect] = []
        self.exits: list[Exit] = []
        self.starting_rect: Rect = (0.0, 0.0, 120.0, 80.0)
        self.simulation: EvacuationSimulation | None = None
        self.running = False
        self.paused = False
        self.accumulator = 0.0
        self.last_clock = time.monotonic()
        self.after_id: str | None = None
        self.tool = "select"
        self.drag_start = None
        self.drag_current = None
        self.selected = None
        self.undo_stack: list[tuple[str, object]] = []
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.pan_start = None

        self.width_var = tk.StringVar(value="120")
        self.height_var = tk.StringVar(value="80")
        self.crowd_var = tk.StringVar(value="500")
        self.exit_width_var = tk.StringVar(value="6")
        self.speed_var = tk.StringVar(value="4")
        self.seed_var = tk.StringVar(value=str(SAMPLE_SEED))
        self.animation_var = tk.StringVar(value="1x")

        self._build_ui()
        self.reset_layout()
        self.redraw_all()

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=8)
        outer.pack(fill=tk.BOTH, expand=True)

        controls = ttk.Frame(outer)
        controls.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))

        canvas_section = ttk.Frame(outer)
        canvas_section.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        ttk.Label(
            controls,
            text="Room and crowd controls",
            font=("TkDefaultFont", 12, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        rows = [
            ("Room width (ft)", self.width_var),
            ("Room height (ft)", self.height_var),
            ("Crowd size (people)", self.crowd_var),
            ("Exit width (ft)", self.exit_width_var),
            ("Walking speed (ft/s)", self.speed_var),
            ("Random seed (seed ID)", self.seed_var),
        ]
        for row, (label, variable) in enumerate(rows, start=1):
            ttk.Label(controls, text=label).grid(row=row, column=0, sticky="w", pady=2)
            ttk.Entry(controls, textvariable=variable, width=12).grid(
                row=row, column=1, sticky="ew", pady=2
            )

        ttk.Label(controls, text="Animation speed").grid(
            row=7, column=0, sticky="w", pady=2
        )
        ttk.Combobox(
            controls,
            textvariable=self.animation_var,
            values=("0.5x", "1x", "2x"),
            state="readonly",
            width=9,
        ).grid(row=7, column=1, sticky="ew", pady=2)

        tool_box = ttk.LabelFrame(controls, text="Canvas tools")
        tool_box.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(10, 4))
        tools = (
            ("Select / move", "select"),
            ("Wall", "wall"),
            ("Exit", "exit"),
            ("Obstacle", "obstacle"),
            ("Starting area", "starting"),
        )
        for index, (text, tool) in enumerate(tools):
            ttk.Button(
                tool_box,
                text=text,
                command=lambda value=tool: self.set_tool(value),
            ).grid(row=index // 2, column=index % 2, padx=2, pady=2, sticky="ew")

        actions = ttk.LabelFrame(controls, text="Actions")
        actions.grid(row=9, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Button(actions, text="Start", command=self.start).grid(
            row=0, column=0, padx=2, pady=2, sticky="ew"
        )
        self.pause_button = ttk.Button(actions, text="Pause", command=self.toggle_pause)
        self.pause_button.grid(row=0, column=1, padx=2, pady=2, sticky="ew")
        ttk.Button(actions, text="Reset", command=self.reset_layout).grid(
            row=1, column=0, padx=2, pady=2, sticky="ew"
        )
        ttk.Button(actions, text="Undo", command=self.undo).grid(
            row=1, column=1, padx=2, pady=2, sticky="ew"
        )
        ttk.Button(actions, text="Clear layout", command=self.clear_layout).grid(
            row=2, column=0, columnspan=2, padx=2, pady=2, sticky="ew"
        )
        ttk.Button(actions, text="Save Scenario", command=self.save_scenario).grid(
            row=3, column=0, padx=2, pady=2, sticky="ew"
        )
        ttk.Button(actions, text="Open Scenario", command=self.open_scenario).grid(
            row=3, column=1, padx=2, pady=2, sticky="ew"
        )
        ttk.Button(
            actions,
            text="Compare Two Scenarios",
            command=self.compare_scenarios,
        ).grid(row=4, column=0, columnspan=2, padx=2, pady=2, sticky="ew")

        live = ttk.LabelFrame(controls, text="Live simulation")
        live.grid(row=10, column=0, columnspan=2, sticky="ew", pady=8)
        self.elapsed_label = ttk.Label(live, text="Elapsed time: 0.0 s")
        self.elapsed_label.grid(row=0, column=0, sticky="w", padx=4, pady=2)
        self.remaining_label = ttk.Label(live, text="People remaining: 500 people")
        self.remaining_label.grid(row=1, column=0, sticky="w", padx=4, pady=2)
        self.evacuated_label = ttk.Label(live, text="People evacuated: 0 people")
        self.evacuated_label.grid(row=2, column=0, sticky="w", padx=4, pady=2)

        results = ttk.LabelFrame(controls, text="Results")
        results.grid(row=11, column=0, columnspan=2, sticky="ew", pady=8)
        self.total_label = ttk.Label(results, text="Total: Not available")
        self.total_label.grid(row=0, column=0, sticky="w", padx=4, pady=2)
        self.time50_label = ttk.Label(results, text="50% evacuation: Not available")
        self.time50_label.grid(row=1, column=0, sticky="w", padx=4, pady=2)
        self.time90_label = ttk.Label(results, text="90% evacuation: Not available")
        self.time90_label.grid(row=2, column=0, sticky="w", padx=4, pady=2)
        self.status_label = ttk.Label(
            results,
            text="Status: Ready",
            wraplength=220,
            justify="left",
        )
        self.status_label.grid(row=3, column=0, sticky="w", padx=4, pady=4)

        canvas_label = ttk.Label(canvas_section, text="Floor plan (feet)")
        canvas_label.pack(anchor="w")
        self.canvas = tk.Canvas(
            canvas_section,
            width=760,
            height=470,
            bg="#f7f7f7",
            highlightthickness=1,
            highlightbackground="#999999",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<ButtonPress-1>", self.on_canvas_press)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<ButtonPress-2>", self.on_pan_press)
        self.canvas.bind("<B2-Motion>", self.on_pan_drag)
        self.canvas.bind("<ButtonPress-3>", self.on_pan_press)
        self.canvas.bind("<B3-Motion>", self.on_pan_drag)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<Configure>", lambda _event: self.redraw_all())

        plot_label = ttk.Label(canvas_section, text="People remaining plot")
        plot_label.pack(anchor="w", pady=(8, 0))
        self.plot = tk.Canvas(
            canvas_section,
            width=760,
            height=170,
            bg="white",
            highlightthickness=1,
            highlightbackground="#999999",
        )
        self.plot.pack(fill=tk.X)

        legend = ttk.Frame(canvas_section)
        legend.pack(fill=tk.X, pady=(4, 0))
        items = (
            ("#37474f", "Wall"),
            ("#1976d2", "Exit"),
            ("#ef6c00", "Obstacle"),
            ("#2e7d32", "People inside"),
            ("#9e9e9e", "Evacuated people"),
        )
        for color, text in items:
            tk.Frame(legend, width=14, height=14, bg=color).pack(
                side=tk.LEFT, padx=(8, 2)
            )
            ttk.Label(legend, text=text).pack(side=tk.LEFT)

    def set_tool(self, tool: str) -> None:
        self.tool = tool
        self.status_label.configure(text=f"Status: Tool selected: {tool}")

    def reset_layout(self) -> None:
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.running = False
        self.paused = False
        self.accumulator = 0.0
        self.pause_button.configure(text="Pause")
        self.width_var.set("120")
        self.height_var.set("80")
        self.crowd_var.set("500")
        self.exit_width_var.set("6")
        self.speed_var.set("4")
        self.seed_var.set(str(SAMPLE_SEED))
        self.animation_var.set("1x")
        self.walls = []
        self.obstacles = [
            (20.0, 20.0, 38.0, 24.0),
            (82.0, 20.0, 100.0, 24.0),
            (20.0, 56.0, 38.0, 60.0),
        ]
        self.exits = [Exit(57.0, 80.0, 63.0, 80.0)]
        self.starting_rect = (0.0, 0.0, 120.0, 80.0)
        self.undo_stack.clear()
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.simulation = None
        self.elapsed_label.configure(text="Elapsed time: 0.0 s")
        self.remaining_label.configure(text="People remaining: 500 people")
        self.evacuated_label.configure(text="People evacuated: 0 people")
        self.total_label.configure(text="Total: Not available")
        self.time50_label.configure(text="50% evacuation: Not available")
        self.time90_label.configure(text="90% evacuation: Not available")
        self.status_label.configure(text="Status: Ready")
        self.redraw_all()

    def clear_layout(self) -> None:
        self.undo_stack.append(("clear", (self.walls[:], self.obstacles[:], self.exits[:], self.starting_rect)))
        self.walls = []
        self.obstacles = []
        self.exits = []
        self.starting_rect = self._room_rect()
        self.status_label.configure(text="Status: Layout cleared")
        self.redraw_all()

    def undo(self) -> None:
        if not self.undo_stack:
            self.status_label.configure(text="Status: Nothing to undo")
            return
        _, data = self.undo_stack.pop()
        if isinstance(data, tuple) and len(data) == 4:
            self.walls, self.obstacles, self.exits, self.starting_rect = data
        self.status_label.configure(text="Status: Undo complete")
        self.redraw_all()

    def save_scenario(self) -> None:
        try:
            room_width = self._range_float(
                self.width_var, 20.0, 300.0, "Room width (ft)"
            )
            room_height = self._range_float(
                self.height_var, 20.0, 300.0, "Room height (ft)"
            )
            crowd_size_float = float(self.crowd_var.get())
            if not math.isfinite(crowd_size_float) or not crowd_size_float.is_integer():
                raise ScenarioError("Crowd size (people) must be an integer")
            crowd_size = int(crowd_size_float)
            if not 100 <= crowd_size <= 2000:
                raise ScenarioError("Crowd size (people) must be from 100 to 2,000")
            exit_width = self._range_float(
                self.exit_width_var, 2.0, 20.0, "Exit width (ft)"
            )
            walking_speed = self._range_float(
                self.speed_var, 1.0, 6.0, "Walking speed (ft/s)"
            )
            random_seed_float = float(self.seed_var.get())
            if not math.isfinite(random_seed_float) or not random_seed_float.is_integer():
                raise ScenarioError("Random seed must be an integer")
            random_seed = int(random_seed_float)
        except (ValueError, OverflowError, ScenarioError) as error:
            messagebox.showerror("Invalid scenario", str(error))
            return

        data = build_scenario(
            room_width,
            room_height,
            crowd_size,
            self.starting_rect,
            exit_width,
            walking_speed,
            self.animation_var.get(),
            random_seed,
            self.walls,
            self.obstacles,
            self.exits,
        )
        try:
            data = validate_scenario(data)
        except ScenarioError as error:
            messagebox.showerror("Invalid scenario", str(error))
            return
        path = filedialog.asksaveasfilename(
            title="Save Scenario",
            defaultextension=".json",
            filetypes=(("Scenario JSON", "*.json"), ("All files", "*.*")),
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as scenario_file:
                json.dump(data, scenario_file, indent=2)
        except (OSError, TypeError) as error:
            messagebox.showerror(
                "Could not save scenario",
                f"Invalid or unreadable save path: {error}",
            )
            return
        self.status_label.configure(text=f"Status: Scenario saved: {path}")

    def open_scenario(self) -> None:
        path = filedialog.askopenfilename(
            title="Open Scenario",
            filetypes=(("Scenario JSON", "*.json"), ("All files", "*.*")),
        )
        if not path:
            return
        try:
            scenario = self._load_scenario_file(path)
        except (json.JSONDecodeError, OSError, ScenarioError) as error:
            messagebox.showerror("Invalid scenario", str(error))
            return

        room = scenario["room"]
        crowd = scenario["crowd"]
        starting = crowd["starting_area"]
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.running = False
        self.paused = False
        self.accumulator = 0.0
        self.pause_button.configure(text="Pause")
        self.width_var.set(str(room["width_ft"]))
        self.height_var.set(str(room["height_ft"]))
        self.crowd_var.set(str(crowd["size_people"]))
        self.starting_rect = (
            starting["x1_ft"],
            starting["y1_ft"],
            starting["x2_ft"],
            starting["y2_ft"],
        )
        self.exit_width_var.set(str(scenario["exit_width_ft"]))
        self.speed_var.set(str(scenario["walking_speed_ft_s"]))
        self.animation_var.set(scenario["animation_speed"])
        self.seed_var.set(str(scenario["random_seed"]))
        self.walls = [
            (wall["x1_ft"], wall["y1_ft"], wall["x2_ft"], wall["y2_ft"])
            for wall in scenario["walls"]
        ]
        self.obstacles = [
            (rect["x1_ft"], rect["y1_ft"], rect["x2_ft"], rect["y2_ft"])
            for rect in scenario["obstacles"]
        ]
        self.exits = [
            Exit(exit["x1_ft"], exit["y1_ft"], exit["x2_ft"], exit["y2_ft"])
            for exit in scenario["exits"]
        ]
        self.undo_stack.clear()
        self.simulation = None
        self.elapsed_label.configure(text="Elapsed time: 0.0 s")
        self.remaining_label.configure(
            text=f"People remaining: {crowd['size_people']} people"
        )
        self.evacuated_label.configure(text="People evacuated: 0 people")
        self.total_label.configure(text="Total: Not available")
        self.time50_label.configure(text="50% evacuation: Not available")
        self.time90_label.configure(text="90% evacuation: Not available")
        self.status_label.configure(text=f"Status: Scenario opened: {path}")
        self.redraw_all()

    def _load_scenario_file(self, path: str):
        with open(path, "r", encoding="utf-8") as scenario_file:
            data = json.load(scenario_file)
        return validate_scenario(data)

    def _load_comparison_file(self, title: str):
        path = filedialog.askopenfilename(
            title=title,
            filetypes=(("Scenario JSON", "*.json"), ("All files", "*.*")),
        )
        if not path:
            return None
        try:
            with open(path, "r", encoding="utf-8") as scenario_file:
                data = json.load(scenario_file)
            validate_scenario(data)
        except json.JSONDecodeError as error:
            messagebox.showerror("Invalid scenario", f"Could not read JSON: {error}")
            return None
        except (OSError, ScenarioError) as error:
            messagebox.showerror("Invalid scenario", str(error))
            return None
        return path, data

    def compare_scenarios(self) -> None:
        first = self._load_comparison_file("Select Scenario One")
        if first is None:
            return
        second = self._load_comparison_file("Select Scenario Two")
        if second is None:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Compare Two Scenarios")
        dialog.geometry("620x360")
        dialog.transient(self.root)

        seed_var = tk.StringVar(value="")
        shared_var = tk.BooleanVar(value=False)
        controls = ttk.Frame(dialog, padding=10)
        controls.pack(fill=tk.X)
        ttk.Checkbutton(
            controls,
            text="Use one shared random seed for both scenarios",
            variable=shared_var,
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(controls, text="Shared seed (seed ID)").grid(
            row=1, column=0, sticky="w", pady=4
        )
        seed_entry = ttk.Entry(
            controls,
            textvariable=seed_var,
            width=14,
            state="disabled",
        )
        seed_entry.grid(row=1, column=1, sticky="w", pady=4)

        def toggle_seed_entry() -> None:
            seed_entry.configure(
                state="normal" if shared_var.get() else "disabled"
            )
            if not shared_var.get():
                seed_var.set("")

        shared_var.trace_add("write", lambda *_args: toggle_seed_entry())

        results_frame = ttk.Frame(dialog, padding=10)
        results_frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(
            results_frame,
            text="Select shared-seed mode if you want the same random starting positions.",
            wraplength=580,
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))

        def run_comparison() -> None:
            shared_seed = None
            if shared_var.get():
                try:
                    shared_seed_float = float(seed_var.get())
                    if (
                        not math.isfinite(shared_seed_float)
                        or not shared_seed_float.is_integer()
                    ):
                        raise ValueError
                    shared_seed = int(shared_seed_float)
                except ValueError:
                    messagebox.showerror(
                        "Invalid shared seed",
                        "Shared seed (seed ID) must be an integer",
                        parent=dialog,
                    )
                    return

            first_path, first_data = first
            second_path, second_data = second
            first_label = os.path.splitext(os.path.basename(first_path))[0]
            second_label = os.path.splitext(os.path.basename(second_path))[0]
            first_run = run_saved_scenario(
                first_data,
                first_label,
                shared_seed,
            )
            second_run = run_saved_scenario(
                second_data,
                second_label,
                shared_seed,
            )

            for widget in results_frame.grid_slaves():
                if int(widget.grid_info()["row"]) > 0:
                    widget.destroy()

            headers = ("Metric", first_label, second_label, "Difference")
            for column, header in enumerate(headers):
                ttk.Label(
                    results_frame,
                    text=header,
                    font=("TkDefaultFont", 9, "bold"),
                    wraplength=150,
                ).grid(row=1, column=column, padx=4, pady=3, sticky="w")

            metrics = (
                ("Total (seconds)", first_run.total_time, second_run.total_time),
                ("50% evacuation (seconds)", first_run.time_50, second_run.time_50),
                ("90% evacuation (seconds)", first_run.time_90, second_run.time_90),
            )
            for row, (metric, first_value, second_value) in enumerate(metrics, start=2):
                first_text = "Not available" if first_value is None else f"{first_value:.2f} s"
                second_text = "Not available" if second_value is None else f"{second_value:.2f} s"
                difference = absolute_difference(first_value, second_value)
                difference_text = (
                    "Not available"
                    if difference is None
                    else f"{difference:.2f} s"
                )
                ttk.Label(results_frame, text=metric).grid(
                    row=row, column=0, padx=4, pady=3, sticky="w"
                )
                ttk.Label(results_frame, text=first_text).grid(
                    row=row, column=1, padx=4, pady=3, sticky="w"
                )
                ttk.Label(results_frame, text=second_text).grid(
                    row=row, column=2, padx=4, pady=3, sticky="w"
                )
                ttk.Label(results_frame, text=difference_text).grid(
                    row=row, column=3, padx=4, pady=3, sticky="w"
                )

            row = 6
            seed_text = (
                f"Shared seed: {shared_seed}"
                if shared_seed is not None
                else f"Seeds: {first_label}={first_run.seed} seed ID, "
                     f"{second_label}={second_run.seed} seed ID"
            )
            ttk.Label(results_frame, text=seed_text, wraplength=580).grid(
                row=row, column=0, columnspan=4, sticky="w", padx=4, pady=(8, 2)
            )
            ttk.Label(
                results_frame,
                text=f"Unreachable people: "
                     f"{first_label}={first_run.unreachable_count} people, "
                     f"{second_label}={second_run.unreachable_count} people",
            ).grid(row=row + 1, column=0, columnspan=4, sticky="w", padx=4, pady=2)
            ttk.Label(
                results_frame,
                text=f"Longer total: {longer_label(first_run, second_run)}",
            ).grid(row=row + 2, column=0, columnspan=4, sticky="w", padx=4, pady=2)

        ttk.Button(
            controls,
            text="Run Comparison",
            command=run_comparison,
        ).grid(row=1, column=2, sticky="e", padx=8)

    def _range_float(
        self,
        variable: tk.StringVar,
        minimum: float,
        maximum: float,
        label: str,
    ) -> float:
        try:
            value = float(variable.get())
        except ValueError:
            raise ScenarioError(f"{label} must be a number")
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ScenarioError(
                f"{label} must be from {minimum:g} to {maximum:g}"
            )
        return value

    def _room_width(self) -> float:
        try:
            value = float(self.width_var.get())
        except ValueError:
            return 120.0
        return min(300.0, max(20.0, value))

    def _room_height(self) -> float:
        try:
            value = float(self.height_var.get())
        except ValueError:
            return 80.0
        return min(300.0, max(20.0, value))

    def _room_rect(self) -> Rect:
        return (0.0, 0.0, self._room_width(), self._room_height())

    def _parse_positive_float(self, variable: tk.StringVar, name: str) -> float:
        try:
            return float(variable.get())
        except ValueError:
            raise ValueError(f"{name} must be a number")

    def start(self) -> None:
        if self.running:
            self.running = False
        try:
            width = self._parse_positive_float(self.width_var, "Room width")
            height = self._parse_positive_float(self.height_var, "Room height")
            crowd = int(float(self.crowd_var.get()))
            exit_width = self._parse_positive_float(self.exit_width_var, "Exit width")
            walking = self._parse_positive_float(self.speed_var, "Walking speed")
            seed = int(float(self.seed_var.get()))
        except (ValueError, OverflowError) as error:
            messagebox.showerror("Invalid input", str(error))
            return

        if not 20.0 <= width <= 300.0:
            messagebox.showerror("Invalid input", "Room width must be from 20 to 300 ft")
            return
        if not 20.0 <= height <= 300.0:
            messagebox.showerror("Invalid input", "Room height must be from 20 to 300 ft")
            return
        if not 100 <= crowd <= 2000:
            messagebox.showerror("Invalid input", "Crowd size must be from 100 to 2,000 people")
            return
        if not 2.0 <= exit_width <= 20.0:
            messagebox.showerror("Invalid input", "Exit width must be from 2 to 20 ft")
            return
        if not 1.0 <= walking <= 6.0:
            messagebox.showerror("Invalid input", "Walking speed must be from 1 to 6 ft/s")
            return

        width = float(width)
        height = float(height)
        left = max(0.0, min(width, self.starting_rect[0]))
        bottom = max(0.0, min(height, self.starting_rect[1]))
        right = max(0.0, min(width, self.starting_rect[2]))
        top = max(0.0, min(height, self.starting_rect[3]))
        self.starting_rect = (
            min(left, right),
            min(bottom, top),
            max(left, right),
            max(bottom, top),
        )

        normalized_exits = []
        for exit in self.exits:
            if abs(exit.y1 - 0.0) < 1e-6 or abs(exit.y1 - height) < 1e-6:
                cx = (exit.x1 + exit.x2) / 2.0
                cx = min(width - exit_width / 2.0, max(exit_width / 2.0, cx))
                y = 0.0 if abs(exit.y1) < height / 2.0 else height
                normalized_exits.append(
                    Exit(cx - exit_width / 2.0, y, cx + exit_width / 2.0, y)
                )
            elif abs(exit.x1 - 0.0) < 1e-6 or abs(exit.x1 - width) < 1e-6:
                cy = (exit.y1 + exit.y2) / 2.0
                cy = min(height - exit_width / 2.0, max(exit_width / 2.0, cy))
                x = 0.0 if abs(exit.x1) < width / 2.0 else width
                normalized_exits.append(
                    Exit(x, cy - exit_width / 2.0, x, cy + exit_width / 2.0)
                )
        self.exits = normalized_exits

        layout = Layout(
            width,
            height,
            list(self.walls),
            list(self.obstacles),
            list(self.exits),
            self.starting_rect,
        )
        try:
            self.simulation = EvacuationSimulation(
                layout,
                crowd,
                exit_width,
                walking,
                seed,
            )
        except RuntimeError as error:
            messagebox.showerror("Could not start", str(error))
            return

        if self.simulation.blocked:
            unreachable = self.simulation.unreachable_count
            self.status_label.configure(
                text=f"Status: Layout blocked — {unreachable} people unreachable"
            )
            self.total_label.configure(text="Total: Not available")
            self.time50_label.configure(text="50% evacuation: Not available")
            self.time90_label.configure(text="90% evacuation: Not available")
            self.remaining_label.configure(
                text=f"People remaining: {crowd} people"
            )
            self.evacuated_label.configure(text="People evacuated: 0 people")
            self.redraw_all()
            return

        self.running = True
        self.paused = False
        self.accumulator = 0.0
        self.last_clock = time.monotonic()
        self.pause_button.configure(text="Pause")
        self.status_label.configure(text="Status: Running")
        self.update_live_labels()
        self.redraw_all()
        self._schedule_tick()

    def toggle_pause(self) -> None:
        if not self.running:
            self.status_label.configure(text="Status: Start a simulation first")
            return
        self.paused = not self.paused
        self.pause_button.configure(text="Resume" if self.paused else "Pause")
        self.status_label.configure(
            text="Status: Paused" if self.paused else "Status: Running"
        )
        self.last_clock = time.monotonic()

    def _animation_multiplier(self) -> float:
        return {"0.5x": 0.5, "1x": 1.0, "2x": 2.0}.get(
            self.animation_var.get(), 1.0
        )

    def _schedule_tick(self) -> None:
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(100, self._tick)

    def _tick(self) -> None:
        self.after_id = None
        if not self.running or self.simulation is None:
            return
        now = time.monotonic()
        elapsed = now - self.last_clock
        self.last_clock = now
        if not self.paused:
            self.accumulator += elapsed * self._animation_multiplier()
            steps = 0
            while self.accumulator >= 0.1 and steps < 20:
                self.accumulator -= 0.1
                result = self.simulation.step()
                steps += 1
                if result.total_time is not None:
                    self.running = False
                    self.status_label.configure(text="Status: Evacuation complete")
                    self._update_result_labels(result)
                    break
        self.update_live_labels()
        self.redraw_all()
        if self.running:
            self._schedule_tick()

    def update_live_labels(self) -> None:
        if self.simulation is None:
            return
        result = self.simulation.result()
        elapsed = self.simulation.time
        remaining = self.crowd_size_from_simulation() - result.evacuated_count
        self.elapsed_label.configure(text=f"Elapsed time: {elapsed:.1f} s")
        self.remaining_label.configure(text=f"People remaining: {remaining} people")
        self.evacuated_label.configure(
            text=f"People evacuated: {result.evacuated_count} people"
        )

    def crowd_size_from_simulation(self) -> int:
        if self.simulation is None:
            return 0
        return self.simulation.crowd_size

    def _update_result_labels(self, result) -> None:
        if result.total_time is None:
            self.total_label.configure(text="Total: Not available")
        else:
            self.total_label.configure(text=f"Total: {result.total_time:.1f} s")
        if result.time_50 is None:
            self.time50_label.configure(text="50% evacuation: Not available")
        else:
            self.time50_label.configure(
                text=f"50% evacuation: {result.time_50:.1f} s"
            )
        if result.time_90 is None:
            self.time90_label.configure(text="90% evacuation: Not available")
        else:
            self.time90_label.configure(
                text=f"90% evacuation: {result.time_90:.1f} s"
            )

    def _base_scale(self) -> float:
        width = self._room_width()
        height = self._room_height()
        canvas_width = max(100, self.canvas.winfo_width())
        canvas_height = max(100, self.canvas.winfo_height())
        base = min((canvas_width - 40) / width, (canvas_height - 40) / height)
        return base * self.zoom

    def _world_to_canvas(self, x: float, y: float) -> tuple[float, float]:
        width = self._room_width()
        height = self._room_height()
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()
        base = min((canvas_width - 40) / width, (canvas_height - 40) / height)
        scale = base * self.zoom
        offset_x = (canvas_width - width * scale) / 2.0 + self.pan_x
        offset_y = (canvas_height - height * scale) / 2.0 + self.pan_y
        return offset_x + x * scale, offset_y + y * scale

    def _canvas_to_world(self, cx: float, cy: float) -> tuple[float, float]:
        width = self._room_width()
        height = self._room_height()
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()
        base = min((canvas_width - 40) / width, (canvas_height - 40) / height)
        scale = base * self.zoom
        offset_x = (canvas_width - width * scale) / 2.0 + self.pan_x
        offset_y = (canvas_height - height * scale) / 2.0 + self.pan_y
        x = (cx - offset_x) / scale
        y = (cy - offset_y) / scale
        return max(0.0, min(width, x)), max(0.0, min(height, y))

    def on_canvas_press(self, event: tk.Event) -> None:
        if self.running:
            self.status_label.configure(
                text="Status: Reset before editing the layout"
            )
            return
        x, y = self._canvas_to_world(event.x, event.y)
        self.drag_start = (x, y)
        self.drag_current = (x, y)
        if self.tool == "select":
            self.selected = self._find_object(x, y)

    def on_canvas_drag(self, event: tk.Event) -> None:
        if self.drag_start is None:
            return
        x, y = self._canvas_to_world(event.x, event.y)
        self.drag_current = (x, y)
        if self.tool == "select" and self.selected is not None:
            sx, sy = self.drag_start
            dx = x - sx
            dy = y - sy
            kind, index = self.selected
            if kind == "wall":
                wall = self.walls[index]
                self.walls[index] = (
                    wall[0] + dx,
                    wall[1] + dy,
                    wall[2] + dx,
                    wall[3] + dy,
                )
            elif kind == "obstacle":
                rect = self.obstacles[index]
                self.obstacles[index] = (
                    rect[0] + dx,
                    rect[1] + dy,
                    rect[2] + dx,
                    rect[3] + dy,
                )
            elif kind == "starting":
                left, bottom, right, top = self.starting_rect
                self.starting_rect = (left + dx, bottom + dy, right + dx, top + dy)
            self.drag_start = (x, y)
        self.redraw_all()

    def on_canvas_release(self, event: tk.Event) -> None:
        if self.drag_start is None:
            return
        x, y = self._canvas_to_world(event.x, event.y)
        sx, sy = self.drag_start
        width = self._room_width()
        height = self._room_height()
        x = max(0.0, min(width, x))
        y = max(0.0, min(height, y))

        if self.tool == "wall" and math.hypot(x - sx, y - sy) > 1.0:
            self.undo_stack.append(("add_wall", self.walls[:]))
            self.walls.append((sx, sy, x, y))
        elif self.tool == "obstacle" and math.hypot(x - sx, y - sy) > 1.0:
            self.undo_stack.append(("add_obstacle", self.obstacles[:]))
            self.obstacles.append((sx, sy, x, y))
        elif self.tool == "starting" and math.hypot(x - sx, y - sy) > 1.0:
            self.undo_stack.append(("add_start", self.starting_rect))
            self.starting_rect = (sx, sy, x, y)
        elif self.tool == "exit":
            try:
                exit_width = float(self.exit_width_var.get())
            except ValueError:
                exit_width = 6.0
            exit_width = min(20.0, max(2.0, exit_width))
            cx = sx
            cy = sy
            distances = (
                ("bottom", cy, 1),
                ("top", height - cy, 1),
                ("left", cx, 1),
                ("right", width - cx, 1),
            )
            side = min(distances, key=lambda item: item[1])[0]
            if side in ("bottom", "top"):
                py = height if side == "bottom" else 0.0
                cx = min(width - exit_width / 2.0, max(exit_width / 2.0, cx))
                self.undo_stack.append(("add_exit", self.exits[:]))
                self.exits.append(Exit(cx - exit_width / 2.0, py, cx + exit_width / 2.0, py))
            else:
                px = 0.0 if side == "left" else width
                cy = min(height - exit_width / 2.0, max(exit_width / 2.0, cy))
                self.undo_stack.append(("add_exit", self.exits[:]))
                self.exits.append(Exit(px, cy - exit_width / 2.0, px, cy + exit_width / 2.0))
            self.status_label.configure(text="Status: Exit added")

        self.drag_start = None
        self.drag_current = None
        self.selected = None
        self.redraw_all()

    def _find_object(self, x: float, y: float):
        for index, wall in enumerate(self.walls):
            if point_segment_distance((x, y), wall) < 2.0:
                return ("wall", index)
        for index, rect in enumerate(self.obstacles):
            left, bottom, right, top = (
                min(rect[0], rect[2]),
                min(rect[1], rect[3]),
                max(rect[0], rect[2]),
                max(rect[1], rect[3]),
            )
            if left <= x <= right and bottom <= y <= top:
                return ("obstacle", index)
        left, bottom, right, top = (
            min(self.starting_rect[0], self.starting_rect[2]),
            min(self.starting_rect[1], self.starting_rect[3]),
            max(self.starting_rect[0], self.starting_rect[2]),
            max(self.starting_rect[1], self.starting_rect[3]),
        )
        if left <= x <= right and bottom <= y <= top:
            return ("starting", -1)
        return None

    def on_pan_press(self, event: tk.Event) -> None:
        self.pan_start = (event.x, event.y)

    def on_pan_drag(self, event: tk.Event) -> None:
        if self.pan_start is None:
            return
        dx = event.x - self.pan_start[0]
        dy = event.y - self.pan_start[1]
        self.pan_x += dx
        self.pan_y += dy
        self.pan_start = (event.x, event.y)
        self.redraw_all()

    def on_mouse_wheel(self, event: tk.Event) -> None:
        if event.delta > 0:
            self.zoom = min(3.0, self.zoom * 1.1)
        else:
            self.zoom = max(0.5, self.zoom / 1.1)
        self.redraw_all()

    def redraw_all(self) -> None:
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("all")
        width = self._room_width()
        height = self._room_height()
        x1, y1 = self._world_to_canvas(0.0, 0.0)
        x2, y2 = self._world_to_canvas(width, height)
        self.canvas.create_rectangle(x1, y1, x2, y2, fill="#ffffff", outline="#111111", width=2)

        for wall in self.walls:
            cx1, cy1 = self._world_to_canvas(wall[0], wall[1])
            cx2, cy2 = self._world_to_canvas(wall[2], wall[3])
            self.canvas.create_line(cx1, cy1, cx2, cy2, fill="#37474f", width=5)
        for rect in self.obstacles:
            rx1, ry1 = self._world_to_canvas(rect[0], rect[1])
            rx2, ry2 = self._world_to_canvas(rect[2], rect[3])
            self.canvas.create_rectangle(
                rx1,
                ry1,
                rx2,
                ry2,
                fill="#ef6c00",
                outline="#8d3b00",
                width=2,
            )
        for exit in self.exits:
            ex1, ey1 = self._world_to_canvas(exit.x1, exit.y1)
            ex2, ey2 = self._world_to_canvas(exit.x2, exit.y2)
            self.canvas.create_line(ex1, ey1, ex2, ey2, fill="#1976d2", width=10)

        sx1, sy1 = self._world_to_canvas(
            min(self.starting_rect[0], self.starting_rect[2]),
            min(self.starting_rect[1], self.starting_rect[3]),
        )
        sx2, sy2 = self._world_to_canvas(
            max(self.starting_rect[0], self.starting_rect[2]),
            max(self.starting_rect[1], self.starting_rect[3]),
        )
        self.canvas.create_rectangle(
            sx1,
            sy1,
            sx2,
            sy2,
            outline="#2e7d32",
            width=2,
            dash=(5, 3),
        )

        if self.drag_current is not None and self.drag_start is not None:
            if self.tool in ("wall", "obstacle", "starting"):
                px1, py1 = self._world_to_canvas(*self.drag_start)
                px2, py2 = self._world_to_canvas(*self.drag_current)
                if self.tool == "wall":
                    self.canvas.create_line(px1, py1, px2, py2, fill="#37474f", width=3)
                else:
                    self.canvas.create_rectangle(
                        px1,
                        py1,
                        px2,
                        py2,
                        outline="#ef6c00" if self.tool == "obstacle" else "#2e7d32",
                        dash=(5, 3),
                        width=2,
                    )

        if self.simulation is not None:
            scale = self._base_scale()
            radius = max(1.5, 0.4 * scale)
            for person in self.simulation.people:
                px, py = self._world_to_canvas(person.x, person.y)
                color = "#9e9e9e" if person.evacuated else "#2e7d32"
                self.canvas.create_oval(
                    px - radius,
                    py - radius,
                    px + radius,
                    py + radius,
                    fill=color,
                    outline=color,
                )

        sx, sy = self._world_to_canvas(width - 12.0, 8.0)
        self.canvas.create_text(
            sx,
            sy,
            text=f"Scale: 1 ft = {self._base_scale():.2f} px",
            anchor="ne",
            fill="#333333",
        )
        self.redraw_plot()

    def redraw_plot(self) -> None:
        if not hasattr(self, "plot"):
            return
        self.plot.delete("all")
        plot_width = max(100, self.plot.winfo_width())
        plot_height = max(100, self.plot.winfo_height())
        left = 58
        right = plot_width - 20
        top = 15
        bottom = plot_height - 32
        self.plot.create_line(left, top, left, bottom, fill="#333333")
        self.plot.create_line(left, bottom, right, bottom, fill="#333333")

        crowd = self.crowd_size_from_simulation()
        if crowd == 0:
            crowd = int(float(self.crowd_var.get())) if self.crowd_var.get().isdigit() else 500
        if crowd < 1:
            crowd = 1
        max_time = 300.0
        points = [(0.0, crowd)]
        if self.simulation is not None:
            points = list(self.simulation.remaining_at_one_second)
            if points and points[-1][1] == 0 and points[-1][0] > 0:
                max_time = max(300.0, points[-1][0] * 1.1)
            elif points:
                max_time = max(300.0, self.simulation.time * 1.1)
        max_time = max(1.0, max_time)

        for tick in range(0, 6):
            value = crowd * tick / 5
            y = bottom - (value / crowd) * (bottom - top)
            self.plot.create_line(left - 4, y, left, y, fill="#333333")
            self.plot.create_text(
                left - 7,
                y,
                text=f"{value:.0f} people",
                anchor="e",
                font=("TkDefaultFont", 8),
            )
        for tick in range(0, 6):
            time_value = max_time * tick / 5
            x = left + (time_value / max_time) * (right - left)
            self.plot.create_line(x, bottom, x, bottom + 4, fill="#333333")
            self.plot.create_text(
                x,
                bottom + 14,
                text=f"{time_value:.0f} s",
                anchor="n",
                font=("TkDefaultFont", 8),
            )

        pixel_points = []
        for time_value, remaining in points:
            x = left + (time_value / max_time) * (right - left)
            y = bottom - (remaining / crowd) * (bottom - top)
            pixel_points.append((x, y))
        if len(pixel_points) >= 2:
            flattened = [coordinate for point in pixel_points for coordinate in point]
            self.plot.create_line(flattened, fill="#1976d2", width=2)
        elif pixel_points:
            x, y = pixel_points[0]
            self.plot.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#1976d2")

        self.plot.create_text(
            (left + right) / 2,
            plot_height - 5,
            text="Elapsed time (seconds)",
            font=("TkDefaultFont", 9),
        )
        self.plot.create_text(
            10,
            (top + bottom) / 2,
            text="People remaining (people)",
            angle=90,
            font=("TkDefaultFont", 9),
        )


def point_segment_distance(point: tuple[float, float], segment: Wall) -> float:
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


def main() -> None:
    root = tk.Tk()
    app = StadiumEvacuationApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
