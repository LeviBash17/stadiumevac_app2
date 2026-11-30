# Stadium Evacuation App

A desktop 2D evacuation simulation built with Python and Tkinter.

## Requirements

- Python 3.11 or newer
- Tkinter
- Windows, macOS, or Linux

The app uses the Python standard library and Tkinter; no third-party Python packages are required.

Tkinter is included with many Python installations. On Linux distributions that separate it from Python, install the operating-system Tkinter package. For example:

- Debian/Ubuntu: `sudo apt install python3-tk`
- Fedora: `sudo dnf install python3-tkinter`

## Install

1. Download or clone this project.
2. Open a terminal in the project directory.
3. Create a virtual environment:

   ```bash
   python3 -m venv .venv
   ```

4. Activate the virtual environment:

   - macOS/Linux:

     ```bash
     source .venv/bin/activate
     ```

   - Windows Command Prompt:

     ```bat
     .venv\Scripts\activate.bat
     ```

   - Windows PowerShell:

     ```powershell
     .venv\Scripts\Activate.ps1
     ```

There are no package dependencies to install.

## Run

With the virtual environment activated, start the app with:

```bash
python app.py
```

You can also run it outside a virtual environment if Python 3.11+ and Tkinter are installed:

```bash
python app.py
```

## Using the App

- Enter room dimensions in feet, crowd size in people, exit width in feet, walking speed in feet per second, and a random seed.
- Use the canvas tools to add walls, exits, obstacles, and a starting area.
- Use **Start**, **Pause/Resume**, **Reset**, and **Undo** to control the simulation.
- Use **Clear layout** to remove the current layout objects.
- Use **Save Scenario** or **Open Scenario** to store or restore a JSON scenario.
- Use **Compare Two Scenarios** to select two JSON files and compare their evacuation results.
- Use the mouse wheel or desktop pan controls to zoom or move around the floor plan.

## Run Validation Tests

From the project directory:

```bash
python -m unittest -v test_app.py
```

The tests cover the fixed-seed evacuation validation cases, blocked layouts, scenario JSON round trips, and scenario comparison behavior.
