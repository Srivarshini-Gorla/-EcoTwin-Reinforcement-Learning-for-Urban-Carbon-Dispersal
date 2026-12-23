import os
import re

NET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sumo_network")

for name in ("routes_car.rou.xml", "routes_bus.rou.xml"):
    p = os.path.join(NET_DIR, name)
    if not os.path.exists(p):
        print("Missing:", name)
        continue
    with open(p) as f:
        txt = f.read()
    before = len(re.findall(r"<vType\b", txt))
    txt = re.sub(r"<vType\b[^>]*?/>", "", txt, flags=re.S)
    txt = re.sub(r"<vType\b.*?</vType>", "", txt, flags=re.S)
    with open(p, "w") as f:
        f.write(txt)
    print(f"{name}: removed {before} vType definition(s)")
