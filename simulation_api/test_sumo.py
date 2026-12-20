from sumo_controller import SumoController

sim = SumoController(gui=True)
sim.start()

print("Traffic lights:", sim.get_traffic_light_ids())

for i in range(300):
    sim.step()
    if i % 50 == 0:
        print(f"Time: {sim.get_time()}s | Vehicles: {len(sim.get_vehicle_ids())}")

sim.close()
print("Simulation finished successfully")
