from sumo_controller import SumoController

sim = SumoController(gui=False)
sim.start()

print("Traffic lights:", list(sim.get_traffic_light_ids()))
total_co2_mg = 0.0

for i in range(300):
    sim.step()
    summary = sim.get_summary()
    total_co2_mg += summary["co2_now_mg_per_s"]  # step length is 1 second

    if i % 50 == 0:
        print("\n--- Step", i, "---")
        print("Summary:", summary)
        vehicles = sim.get_vehicle_data()
        print("First 3 vehicles:", vehicles[:3])
        queues = sim.get_lane_queues()
        busy = {k: v for k, v in queues.items() if v["halting"] > 0}
        print("Lanes with halted vehicles:", busy)
        print("Traffic light states:", sim.get_traffic_light_states())

sim.close()
print("\nTotal CO2 emitted (g):", round(total_co2_mg / 1000, 2))
print("Day 2 test finished successfully")
