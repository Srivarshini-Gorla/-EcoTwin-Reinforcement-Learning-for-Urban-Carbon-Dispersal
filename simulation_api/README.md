# EcoTwin - Simulation and API module (Kishore)

This folder holds the SUMO traffic simulation and the TraCI code that reads and
controls it. The FastAPI and WebSocket layer will be added here in Week 2.

## Requirements
- Windows with Eclipse SUMO installed (tested with SUMO 1.29.0)
- Environment variable SUMO_HOME set (for example C:\Program Files\SUMO)
- Python 3 and Git

## One-time setup
Run these from the simulation_api folder:

    python -m venv venv
    .\venv\Scripts\python.exe -m pip install -r requirements.txt

## Generate traffic
Cars and buses, with fixed random seeds so every run uses the same demand.
Levels: low, medium, high.

    .\venv\Scripts\python.exe generate_traffic.py medium

## Run the checks
    .\venv\Scripts\python.exe run_all_checks.py

## Files
- sumo_network/network.net.xml: 2x2 grid, 4 traffic-light intersections
- sumo_network/vtypes.add.xml: car and bus vehicle types
- sumo_network/routes_car.rou.xml, routes_bus.rou.xml: generated traffic
- sumo_network/simulation.sumocfg: SUMO configuration (600 s)
- sumo_controller.py: start, step and close SUMO; vehicle, lane and signal data
- signal_data.py: per-intersection info and metrics; set_phase and set_phase_duration
- emission_collector.py: per-vehicle CO2 totals in grams
- generate_traffic.py: creates routes for the chosen demand level
- baseline_run.py: fixed-time baseline (argument: green seconds)
- test_day2.py to test_day6.py: checks for each day's work
- run_all_checks.py: runs all of the above and prints PASS or FAIL

## Results
Output goes to the results folder in the repo root:
- results/baseline: fixed-time time series (CSV) and summaries (JSON)
- results/emissions: CO2 time series, per-vehicle totals and summary
- results/day3_intersections.json: intersection positions and phases
- results/day4_demand_report.json: demand and gridlock report

See docs/data_format.md for field names and units.

## Known limits
- The network has no geographic projection yet. Coordinates are SUMO metres.
- The pollution heatmap will be an emission-intensity estimate, not a validated
  atmospheric dispersion model.
