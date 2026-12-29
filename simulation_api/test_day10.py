import json
import sys
import time

import traci
from simulation_manager import get_manager, SimulationError

m = get_manager()
errors = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        errors.append(msg)


def wait_for(cond, timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.1)
    return False


def sumo_loaded():
    try:
        return traci.isLoaded()
    except Exception:
        return False


try:
    print("\n[1] Full fast run (120 steps)")
    m.start(mode="fixed", steps_per_second=0, max_steps=120)
    check(wait_for(lambda: m.status()["state"] == "finished"), "run reaches state 'finished'")
    st = m.status()
    snap = m.get_snapshot()
    print("   status:", st)
    check(st["step"] == 120, "ran exactly 120 steps")
    check(snap is not None and snap["time"] >= 119, "snapshot time advanced")
    check(len(snap["vehicles"]) > 0, f"snapshot has vehicles ({len(snap['vehicles'])})")
    check(len(snap["signals"]) == 4, "4 traffic light signals in snapshot")
    check(len(snap["intersections"]) == 4, "4 intersections with metrics")
    check(snap["metrics"]["co2_total_g"] > 0, f"total CO2 > 0 ({snap['metrics']['co2_total_g']} g)")
    check(len(snap["heatmap"]) > 0, f"heatmap has cells ({len(snap['heatmap'])})")
    check("lat" in snap["vehicles"][0] and "lon" in snap["vehicles"][0], "vehicles carry lat/lon")
    check(not sumo_loaded(), "SUMO connection closed after the run")
    print(f"   snapshot size: {len(json.dumps(snap)) / 1024:.1f} KB (matters for WebSocket on Day 13)")

    print("\n[2] Double start, pause, resume, stop")
    m.start(mode="fixed", steps_per_second=20, max_steps=590)
    check(wait_for(lambda: m.status()["step"] >= 5, 30), "second run is stepping")
    refused = False
    try:
        m.start()
    except SimulationError as e:
        refused = True
        print("   refused with:", e)
    check(refused, "second start() while running is refused")
    m.pause()
    time.sleep(0.3)
    s1 = m.status()["step"]
    time.sleep(0.6)
    s2 = m.status()["step"]
    check(m.status()["state"] == "paused" and s2 - s1 <= 1, f"paused: steps frozen ({s1} -> {s2})")
    m.resume()
    check(wait_for(lambda: m.status()["step"] > s2 + 3, 15), "resume continues stepping")
    m.stop()
    check(m.status()["state"] == "stopped", "stop() sets state 'stopped'")
    check(not sumo_loaded(), "SUMO connection closed after stop")

    print("\n[3] Reset")
    m.start(mode="fixed", steps_per_second=20, max_steps=590)
    check(wait_for(lambda: m.status()["step"] >= 15, 30), "run reached step 15")
    m.reset()
    st = m.status()
    check(st["state"] == "running" and st["step"] < 10, f"reset restarted the run (step {st['step']})")
    m.stop()

    print("\n[4] Unavailable and unknown modes")
    for bad in ("rl", "banana"):
        raised = False
        try:
            m.start(mode=bad)
        except SimulationError as e:
            raised = True
            print(f"   '{bad}' refused:", e)
        check(raised, f"mode '{bad}' is refused")

    print("\n[5] Stop when nothing is running")
    m.stop()
    check(m.status()["state"] == "idle", "stop() on idle is harmless")
finally:
    m.stop()

if errors:
    print("\nFAILED CHECKS:")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("\nDay 10 test finished successfully")
