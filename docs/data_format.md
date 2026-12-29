# EcoTwin data format (simulation side)

Owner: Kishore. Shared with Aniket (RL) and Srivarshini (dashboard).
This describes what the code produces today. Names and units may change only
after we agree on it as a team.

## Units
- Time: seconds of simulation time (step length 1 s)
- x, y: SUMO network coordinates in metres (no lat/lon yet; conversion is planned for Day 9)
- Speed: m/s
- Waiting time: SUMO waiting time in seconds (time at speed below 0.1 m/s,
  measured over SUMO's default 100 s memory window)
- CO2 rate: mg/s (SUMO's native unit); totals are reported in grams

## Vehicles (SumoController.get_vehicle_data)
List of objects:

    {"id": "car0", "x": 12.5, "y": 40.2, "speed": 8.3, "waiting_time": 0.0, "co2": 1850.4}

(values are examples only)

## Lanes (SumoController.get_lane_queues)
lane id -> {"halting": number of stopped vehicles, "vehicles": vehicles on the lane}

## Traffic lights (SumoController.get_traffic_light_states)
traffic light id -> {"state": "GGrrGGrr", "phase": 2}
G = green, y = yellow, r = red; one character per controlled lane link.

## Summary (SumoController.get_summary)
time, vehicle_count, average_speed (m/s), average_wait_time (s), total_queue
(halted vehicles), co2_now_mg_per_s

## Intersections (signal_data.py)
- get_intersection_info(): per intersection x, y, program, num_phases,
  phase_states, phase_durations, current_phase, time_to_switch,
  controlled_lanes
- get_intersection_metrics(): per intersection halting, vehicles,
  waiting_time (sum over its lanes, s), co2_mg_per_s, phase
- set_phase(tl_id, phase_index): force a phase (RL actions will use this)
- set_phase_duration(tl_id, seconds): change the remaining time of the current phase

## Emissions (emission_collector.py)
EmissionCollector.update() is called once after every step. It returns the
total CO2 rate in mg/s for that step. Cumulative totals are in grams, split
by vehicle type (car, bus).

## Result files (results folder)
- baseline/fixed_gNN_timeseries.csv: time, vehicles, avg_wait_s, avg_speed_mps, queue, co2_mg_per_s
- baseline/fixed_gNN_summary.json: mode, green_s, yellow_s, steps, avg_waiting_time_s,
  avg_queue_length, total_co2_g, avg_travel_time_s, vehicles_completed, teleports
- emissions/day6_timeseries.csv: time, vehicles, co2_mg_per_s, car_mg_per_s, bus_mg_per_s, cumulative_g
- emissions/day6_per_vehicle.csv: vehicle_id, type, total_co2_g
- emissions/day6_summary.json: total_co2_g, vehicles_seen, by_type

## For fair comparisons
Fixed-time and RL runs must use the same network, the same route files and the
same number of steps (590). Re-run the baseline whenever the network or
demand changes.

## Simulation manager (simulation_manager.py)
get_manager() returns the one SimulationManager. Methods: start(mode, steps_per_second,
max_steps, gui), stop(), pause(), resume(), reset(), status(), get_snapshot().
Only one simulation can run at a time; a second start() raises SimulationError.
Modes: "fixed" (works now), "rl" (not available until Week 3).
States: idle, running, paused, finished, stopped, error.

status(): state, mode, step, max_steps, sim_time, steps_per_second, error

get_snapshot() (cached after every step, never calls SUMO):
- state, mode, step, time
- vehicles: id, x, y, lat, lon, speed, waiting_time, co2 (mg/s)
- signals: traffic light id -> {state, phase}
- intersections: id -> {halting, vehicles, waiting_time, co2_mg_per_s, phase}
- intersection_pollution: id -> {co2_now_mg_per_s, cumulative_g}
- metrics: vehicle_count, average_speed, average_wait_time, total_queue,
  co2_now_mg_per_s, co2_total_g
- heatmap: list of {lat, lon, level 0..1, intensity_g, cumulative_g}
  (emission-intensity estimate, refreshed every 5 steps)
