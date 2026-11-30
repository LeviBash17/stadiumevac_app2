# Stadium Evacuation App Spec

## Purpose

This app helps students and building planners explore how room layout, exit placement, and crowd size affect evacuation time. It is an educational 2D simulation, not a life-safety design or code-compliance tool.

## Inputs

- Room width and height in feet; default 120 ft by 80 ft; allowed range 20–300 ft each.
- Crowd size in people; default 500; allowed range 100–2,000.
- Crowd starting area: entire room or a user-drawn rectangular region.
- Walls, exits, and obstacles (for example, seat blocks) placed on the floor-plan canvas.
- Exit width in feet; default 6 ft; allowed range 2–20 ft.
- Walking speed in feet per second; default 4 ft/s; allowed range 1–6 ft/s.
- Simulation controls: Start, Pause/Resume, Reset, and animation speed.
- Canvas editing tools: select/move, wall, exit, rectangular obstacle, starting-area rectangle, and undo/clear-all.
- Wall and obstacle objects are solid axis-aligned or drawn line segments; exits are line segments placed on a room boundary and may not overlap another exit or extend outside the room.
- Every exit uses the configured exit width. Its drawn opening length must equal that width, and its clear width is the full opening length. People are assigned to exits by the shortest reachable grid path; each exit has its own service capacity of 24 people/minute per foot of width.
- Every canvas object uses one consistent drawing unit: feet. The canvas displays a scale label and supports pan and zoom on touch devices.

## Calculations

- People move toward the nearest reachable exit along a path that avoids walls and obstacles. Distances are measured in feet.
- Free-flow speed is the entered walking speed. To represent crowding, speed decreases as local crowd density rises. For the first version, use `speed = free_flow_speed * max(0.2, 1 - density / 5)`, where density is people per square meter and 5 people/m² is the jam-density threshold. Convert room dimensions from feet to meters for density calculations.
- Compute local density for each person using the people within a 2-meter-radius circular neighborhood, divided by that circle's area in square meters. Exclude the person being measured from the count. Recompute density at every 0.1-second simulation step.
- Each person is represented as a 0.4-foot-radius circle for movement and collision calculations.
- Use a fixed 0.1-second simulation step while animation playback may run at 0.5x, 1x, or 2x speed. Pausing stops both simulation and animation time.
- Animation speed changes the rate of simulated time relative to real time: 0.5x advances 0.05 simulated seconds per 0.1 real seconds, 1x advances 0.1 seconds, and 2x advances 0.2 seconds. Physics updates remain in fixed 0.1-second steps; accumulate elapsed simulation time and run the required number of steps. Pause freezes the accumulator.
- Before the first step, generate a navigable grid over the room and find paths for people to exits. Grid cells are 1 foot square and are blocked when they intersect a wall or obstacle. Recalculate paths for the active layout before simulation starts.
- Movement follows a shortest-path route through the center points of unblocked 1-foot grid cells. People move at their current density-adjusted speed toward the next cell center, then toward the exit. Treat people as circles of radius 0.4 ft. Reject candidate moves that intersect walls or obstacles or overlap another person; resolve people in stable ascending person-ID order each step. If a move is rejected, that person waits for the step. This deterministic rule is the collision and tie-breaking policy.
- Nearest reachable exit means the reachable exit with the shortest grid-path distance from the person's starting position. Recalculate this assignment only before simulation starts.
- Each exit has a maximum flow of 24 people per minute per foot of clear exit width. For an exit of width `w` feet, its service rate is `24w` people/minute. People queue when they reach a busy exit; only the exit's service rate can pass them through.
- When a person reaches within 0.5 foot of an assigned exit, the person joins that exit's queue ordered by arrival time and then by stable person ID. Each exit accumulates service credit at `24 × clear_width` people/minute; fractional credit carries across steps, and a person is released when credit reaches one. Release occurs at the first simulation-step boundary at which credit is at least one; excess credit carries forward. A released person is marked evacuated at that boundary and is no longer included in movement or density calculations.
- At each time step, update each person's movement, queue position, and exit status. Record the time when each person exits.
- Total evacuation time is the time the last person exits. The 50% and 90% times are linear-interpolated times at which the remaining-person count reaches 50% and 10%, respectively. Report 0 seconds if the starting crowd is zero.
- The people-remaining plot shows the number still inside at every 1-second recorded time and includes the initial count at time 0. At 100% evacuation, the final recorded point must be (reported total evacuation time, 0).
- Validation estimate for 500 people and one 6 ft exit: maximum flow is `24 × 6 = 144 people/min`; ideal door-service time is `500 / 144 = 3.47 min`, or about 208 seconds. The simulated evacuation should take longer because people need time to reach the exit.
- Before movement, check every person's start position for a path to an exit. If any person is unreachable, abort the run before movement, show a clear layout-blocked message and the unreachable-person count, and mark total, 50%, 90%, and plot results as not available. Do not report zero times as if evacuation completed.

## Outputs

- An editable 2D floor plan with walls, exits, obstacles, and people shown during the simulation.
- Live elapsed time, number of people still inside, and number evacuated, with units or labels.
- Total evacuation time and the 50% and 90% evacuation times, in seconds or minutes.
- A plot of people remaining versus time.
- A clear message if the layout blocks a person from reaching any exit.

## Look and feel

- Single-page app with a floor-plan canvas, a compact control panel, and a results area.
- Start with a sample room, one 6 ft exit, a few seat-block obstacles, and 500 people so the app is useful immediately.
- Use distinct colors and a legend for walls, exits, obstacles, people inside, and evacuated people.
- Provide clear labels, units, and brief instructions. Support desktop window resizing, canvas pan and zoom, and a compact layout at smaller desktop-window sizes.

## Validation

Use a 120 ft by 80 ft empty room, 500 people, one 6 ft exit in the middle of one wall, and the starting area set to the entire room. Generate the 500 starting positions deterministically from a fixed random seed and keep at least 0.4 feet from walls and obstacles. By hand, compute the ideal door-service time: `500 people / (24 people/min/ft × 6 ft) = 3.47 min = 208 seconds`.

Required validation results:
- The simulated total evacuation time is at least the ideal door-service lower bound of 208.33 seconds.
- The simulation reports no unreachable people.
- The 50% time is less than or equal to the 90% time, and the 90% time is less than or equal to the total evacuation time.
- The people-remaining plot reaches 0 at exactly the reported total evacuation time.
- Record the simulated total, 50%, and 90% times with the fixed seed used to reproduce the run.
- The validation run is considered reproducible when rerunning with the same inputs and fixed seed produces the same reported times within 0.1 second.

Use fixed seed 42 for simulation cases. The hand-calculated expected values below come from the service-rate equation in this spec: `24 people/min/ft × exit width`.

For each case, use the same room dimensions and exit placement as the 500-person validation setup unless the table says otherwise. Generate starting positions deterministically with seed 42 and record the simulated total, 50%, and 90% times. The actual total may be greater than the ideal door-service time because people need time to walk and queue. Also verify that the 50% time is less than or equal to the 90% time, the 90% time is less than or equal to the total, and the people-remaining plot reaches zero at the reported total evacuation time.

| Case | Inputs | Expected value and check | Actual result |
|---|---|---|---|
| 1: 24 people, 6 ft exit | 120 ft × 80 ft room; 24 people; one 6 ft exit in the middle of one wall; starting area spread across the room; fixed seed 42 | Hand calculation: capacity is `24 × 6 = 144 people/min`, or 2.4 people/s. Ideal door-service time is `24 / 2.4 = 10 seconds`. The simulated total must be at least 10 seconds, with no unreachable people. | Total: 25.0 s; 50%: 18.7 s; 90%: 24.36 s; unreachable: 0 people |
| 2: 500 people, 6 ft exit | 120 ft × 80 ft room; 500 people; one 6 ft exit in the middle of one wall; starting area spread across the room; fixed seed 42 | Hand calculation: ideal door-service time is `500 / 2.4 = 208.33 seconds`. The simulated total must be at least 208.33 seconds, with no unreachable people. | Total: 208.4 s; 50%: 104.2 s; 90%: 187.6 s; unreachable: 0 people |
| 3: Proportionality check | Repeat Case 2 with a 12 ft exit; fixed seed 42 | Property check: doubling exit width doubles capacity from 144 to 288 people/min and halves ideal service time from 208.33 to 104.17 seconds. The simulated total must be at least 104.17 seconds, with no unreachable people. | Total: 104.2 s; 50%: 52.1 s; 90%: 93.8 s; unreachable: 0 people |

## Out of scope

- Certification or code-compliance analysis for real buildings.
- Smoke, fire, visibility, injury, panic, mobility limitations, or emergency responder behavior.
- Detailed human decision-making, group behavior, or a claim that the simulation predicts real evacuation times.
- Three-dimensional buildings, stairs, elevators, or multiple floors in the first version.

## Required features

Save/Open Scenarios and Compare Two Scenarios below are required first-version features and must pass their acceptance criteria.

## Optional features

The following features are optional additions after the required features pass validation:

- Show an exit-use summary with the number and percentage of people who left through each exit, so users can spot overloaded or underused exits.
- Add a crowd-density overlay that highlights congested areas during the simulation. This is an original feature idea beyond the assignment's examples.
### Save and Open Scenarios

Users can save a room setup as a JSON file and open it later.

A saved scenario includes:
- A JSON format version
- Room width and height
- Crowd size and starting area
- Exit width
- Walking speed and animation speed
- Walls, exits, and obstacles, including their positions and dimensions
- The random seed used to generate starting positions

Numeric values must use the ranges defined in the Inputs section. File validation must reject unknown dimensions or object types and preserve the current setup if any required value is missing or invalid.

The app provides **Save Scenario** and **Open Scenario** controls. When saving, the app writes a JSON file at the location selected by the user. When opening a file, the app checks that its format version and data are valid before replacing the current setup. Unsupported format versions or unreadable/invalid JSON show a clear error and keep the current setup unchanged.

Unknown JSON fields may be ignored, but they must not alter loaded settings or simulation behavior.

**Acceptance criteria:**
- Saving a scenario creates a JSON file the user chooses where to save.
- Opening that file restores the layout and settings.
- Saving and reopening a scenario preserves its random seed.
- Saving and reopening preserves the exit width and animation speed.
- Invalid, unreadable, or unsupported-format JSON produces a clear error without clearing or changing the current setup.

### Compare Two Scenarios

Users can compare evacuation results from two saved scenarios. The app runs both scenarios using the same simulation rules and displays their total, 50%, and 90% evacuation times side by side.

The comparison identifies each scenario by its filename or a label the user enters. It shows the absolute difference in seconds for total, 50%, and 90% evacuation times, and also indicates which scenario has the longer time. By default, each scenario uses the random seed saved in its file. The user may explicitly set one shared seed before comparison for a controlled layout-only comparison.

Users can compare different layouts or settings, such as changing the exit width while keeping the room, crowd size, and random seed the same. The app reruns both scenarios from their saved settings rather than relying on stored previous-result values. If saved timing results are not available, the app runs each scenario and reports missing or unavailable results as not available.

**Acceptance criteria:**
- The user can select two saved scenario files to compare.
- The app displays each scenario’s total, 50%, and 90% evacuation times.
- The app displays the absolute time difference for total, 50%, and 90% times and identifies the longer scenario.
- By default, the comparison uses the random seed saved with each scenario.
- A shared-seed comparison uses the seed explicitly chosen by the user and records that seed in the comparison results.
- If either scenario cannot run because people are unreachable, the app shows the unreachable-person count and does not display invalid 50% or 90% times.
- If a comparison cannot run or timing data is unavailable, the app clearly reports "Not available" for the affected result.

## Platform

- Application type: Desktop app
- Interface: Python with Tkinter
- Launch command: `python app.py`
- Supported Python: Python 3.11 or newer
- Operating systems: Windows, macOS, and Linux, provided Python and Tkinter are installed
- Dependency policy: Use the Python standard library and Tkinter wherever possible; do not add a third-party package unless it is needed for a required feature
- Third-party dependencies: None planned for the first version
- Setup: Create a virtual environment, activate it, and install only packages listed in `requirements.txt`; Tkinter must be available from the Python installation
- Compatibility testing: Smoke-test launch, canvas editing, simulation, and result plotting on Windows, macOS, and Linux before release
