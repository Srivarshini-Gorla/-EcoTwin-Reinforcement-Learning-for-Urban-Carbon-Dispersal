import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NET_DIR = os.path.join(BASE_DIR, "sumo_network")

# seconds between insertions: (car period, bus period)
LEVELS = {"low": (4.0, 40.0), "medium": (2.5, 25.0), "high": (1.5, 15.0)}

VTYPES = """<additional>
    <vType id="car" vClass="passenger" length="4.5" accel="2.6" decel="4.5" maxSpeed="13.89" color="0,128,255"/>
    <vType id="bus" vClass="bus" length="12" accel="1.2" decel="4.0" maxSpeed="11.11" color="255,165,0"/>
</additional>
"""

SUMOCFG = """<configuration>
    <input>
        <net-file value="network.net.xml"/>
        <route-files value="routes_car.rou.xml,routes_bus.rou.xml"/>
        <additional-files value="vtypes.add.xml"/>
    </input>
    <time>
        <begin value="0"/>
        <end value="600"/>
        <step-length value="1"/>
    </time>
    <report>
        <no-step-log value="true"/>
    </report>
</configuration>
"""


def generate(level="medium", duration=600):
    if level not in LEVELS:
        sys.exit(f"Level must be one of {list(LEVELS)}")
    sumo_home = os.environ.get("SUMO_HOME", r"C:\Program Files\SUMO")
    rt = os.path.join(sumo_home, "tools", "randomTrips.py")
    car_p, bus_p = LEVELS[level]

    with open(os.path.join(NET_DIR, "vtypes.add.xml"), "w") as f:
        f.write(VTYPES)
    with open(os.path.join(NET_DIR, "simulation.sumocfg"), "w") as f:
        f.write(SUMOCFG)

    for vtype, period, seed in (("car", car_p, 42), ("bus", bus_p, 43)):
        cmd = [sys.executable, rt, "-n", "network.net.xml",
               "-o", f"trips_{vtype}.trips.xml", "-r", f"routes_{vtype}.rou.xml",
               "-e", str(duration), "-p", str(period), "--fringe-factor", "10",
               "--prefix", vtype, "--seed", str(seed),
               "--trip-attributes", f'type="{vtype}"',
               "--additional-files", "vtypes.add.xml"]
        print("Generating", vtype, "traffic, period", period, "s ...")
        subprocess.run(cmd, cwd=NET_DIR, check=True)

    for vtype in ("car", "bus"):
        path = os.path.join(NET_DIR, f"routes_{vtype}.rou.xml")
        with open(path) as f:
            n = f.read().count("<vehicle ")
        print(f"  {vtype}: {n} vehicles in route file")
    import re
    for vtype in ("car", "bus"):
        p = os.path.join(NET_DIR, f"routes_{vtype}.rou.xml")
        with open(p) as f:
            txt = f.read()
        txt = re.sub(r"<vType\b[^>]*?/>", "", txt, flags=re.S)
        txt = re.sub(r"<vType\b.*?</vType>", "", txt, flags=re.S)
        with open(p, "w") as f:
            f.write(txt)
    print("Demand level:", level, "- config updated")


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "medium")

