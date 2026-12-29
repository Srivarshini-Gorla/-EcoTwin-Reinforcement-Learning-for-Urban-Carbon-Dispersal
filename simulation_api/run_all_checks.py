import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))

CHECKS = [
    ("Day 2 vehicle/queue/signal data", "test_day2.py", []),
    ("Day 3 intersection metrics + phase control", "test_day3.py", []),
    ("Day 4 car/bus demand + gridlock check", "test_day4.py", []),
    ("Day 5 fixed-time baseline", "baseline_run.py", ["30"]),
    ("Day 6 CO2 collection", "test_day6.py", []),
    ("Day 8 emission grid", "test_day8.py", []),
    ("Day 9 geo conversion and map data", "test_day9.py", []),
    ("Day 10 simulation manager", "test_day10.py", []),
]

if "SUMO_HOME" not in os.environ:
    os.environ["SUMO_HOME"] = r"C:\Program Files\SUMO"

results = []
for label, script, args in CHECKS:
    print(f"Running: {label} ...", flush=True)
    start = time.time()
    try:
        p = subprocess.run([sys.executable, script] + args, cwd=BASE,
                           capture_output=True, text=True, timeout=300)
        ok = p.returncode == 0
        out = (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        ok, out = False, "Timed out after 300 s"
    secs = round(time.time() - start, 1)
    results.append((label, ok, secs))
    if not ok:
        print("  FAILED. Last lines of output:")
        for line in out.strip().splitlines()[-15:]:
            print("   ", line)

print("\n===== Summary =====")
for label, ok, secs in results:
    print(f"{'PASS' if ok else 'FAIL'}  {label}  ({secs}s)")

failed = [r for r in results if not r[1]]
print("\nAll checks passed." if not failed else f"\n{len(failed)} check(s) failed.")
sys.exit(1 if failed else 0)



