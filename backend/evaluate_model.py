"""Compare the trained agent with fixed-time control on unseen traffic.

    python evaluate_model.py              full evaluation, writes results/rl/
    python evaluate_model.py --quick      official demand only, prints the table
    python evaluate_model.py --calibrate  print the reward normalisation constants
"""
import argparse
import csv
import json
from dataclasses import fields

import numpy as np

import demand
from config import BEST_DIR, RESULTS_DIR
from model_loader import Policy
from observation import FEATURES_PER_INTERSECTION
from reward_function import TrafficState
from rl_environment import EcoTwinEnv, run_episode

LOWER_IS_BETTER = ("avg_waiting_time_s", "avg_queue_length", "total_co2_g", "avg_travel_time_s")
# Short cycles matter: on this small, evenly loaded network they are the hardest to beat
FIXED_GREENS = (5, 10, 20, 30, 40)


def longest_queue(observation):
    """Simple non-learning rule: green for the axis with the longer queue.

    A reference point for how much of the gain comes from reacting to traffic at all.
    """
    queue = observation.reshape(-1, FEATURES_PER_INTERSECTION)[:, 4:8]
    ns, ew = queue[:, 0] + queue[:, 2], queue[:, 1] + queue[:, 3]
    return np.where(ns > ew, 0, np.where(ew > ns, 1, 2))


def evaluate(env, scenarios, policy=None, fixed_green=None) -> list[dict]:
    return [run_episode(env, s, policy, fixed_green)["summary"] for s in scenarios]


def average(rows) -> dict:
    return {key: round(float(np.mean([row[key] for row in rows])), 3) for key in rows[0]}


def score(result: dict, reference: dict) -> float:
    """Mean ratio to the reference controller over the four traffic metrics. Lower is better."""
    return float(np.mean([result[key] / reference[key] for key in LOWER_IS_BETTER]))


def calibrate():
    env = EcoTwinEnv()
    states = [state for scenario in demand.TRAIN[:15]
              for state in run_episode(env, scenario, fixed_green=30)["states"]]
    for field in fields(TrafficState):
        print(f"{field.name} = {np.mean([getattr(s, field.name) for s in states]):.2f}")


def print_table(title, results):
    keys = list(next(iter(results.values())))
    print(f"\n{title}\n{'controller':<16}" + "".join(f"{key:>22}" for key in keys))
    for name, row in results.items():
        print(f"{name:<16}" + "".join(f"{row[key]:>22}" for key in keys))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default=str(BEST_DIR), help="folder holding policy.npz")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--calibrate", action="store_true")
    args = parser.parse_args()
    if args.calibrate:
        return calibrate()

    controllers = {f"fixed_{green}s": {"fixed_green": green} for green in FIXED_GREENS}
    controllers["longest_queue"] = {"policy": longest_queue}
    controllers["ppo"] = {"policy": Policy.load(args.model)}
    groups = {"official": [demand.OFFICIAL]}
    if not args.quick:
        for level in demand.LEVELS:
            groups[level] = [s for s in demand.TEST if s.startswith(level)]
        demand.prepare(demand.TEST)

    env = EcoTwinEnv({"track_metrics": True})
    rows, report = [], {}
    for group, scenarios in groups.items():
        report[group] = {}
        for name, kwargs in controllers.items():
            results = evaluate(env, scenarios, **kwargs)
            rows += [{"group": group, "scenario": s, "controller": name, **r}
                     for s, r in zip(scenarios, results)]
            report[group][name] = average(results)
        print_table(f"{group} demand ({len(scenarios)} scenarios)", report[group])
    if args.quick:
        return None

    test_rows = [row for row in rows if row["group"] != "official"]
    report["test_average"] = {
        name: average([{k: v for k, v in row.items()
                        if k not in ("group", "scenario", "controller")}
                       for row in test_rows if row["controller"] == name])
        for name in controllers}
    print_table("average over all unseen test demand", report["test_average"])

    best_fixed = min((f"fixed_{g}s" for g in FIXED_GREENS),
                     key=lambda n: score(report["test_average"][n],
                                         report["test_average"]["fixed_30s"]))
    report["best_fixed"] = best_fixed
    report["ppo_change_percent"] = {
        reference: {key: round(100 * (report["test_average"]["ppo"][key]
                                      / report["test_average"][reference][key] - 1), 1)
                    for key in LOWER_IS_BETTER}
        for reference in (best_fixed, "longest_queue")}
    print("\nPPO change in %:", json.dumps(report["ppo_change_percent"], indent=2))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with open(RESULTS_DIR / "evaluation_runs.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    from plots import plot_comparison, plot_timeline
    plot_comparison(report["test_average"], RESULTS_DIR / "comparison.png")
    plot_timeline({name: run_episode(env, demand.OFFICIAL, **controllers[name])["timeline"]
                   for name in (best_fixed, "ppo")}, RESULTS_DIR / "timeline_official.png")
    print(f"\nSaved to {RESULTS_DIR}")


if __name__ == "__main__":
    main()
