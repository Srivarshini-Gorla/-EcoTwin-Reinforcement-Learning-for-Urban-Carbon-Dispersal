"""Train the traffic signal agent with PPO (Ray RLlib).

    python train_ppo.py --config base            train one configuration
    python train_ppo.py --select                 copy the best run to checkpoints/best

Every few iterations the policy is tested on validation traffic it never trains
on. The checkpoint with the best validation score is kept, not the last one.
"""
import argparse
import csv
import json
import shutil
import time
from datetime import datetime

import numpy as np
# Ray must be imported before SUMO starts: on Windows, libsumo and pyarrow ship
# conflicting Arrow DLLs and pyarrow fails to load if libsumo came first.
from ray.rllib.algorithms.ppo import PPOConfig
from ray.rllib.core.rl_module.default_model_config import DefaultModelConfig

import demand
from config import BEST_DIR, CHECKPOINT_DIR, RESULTS_DIR
from evaluate_model import average, evaluate, score
from model_loader import Policy
from rl_environment import EcoTwinEnv

# Differences from BASE, so a comparison shows the effect of one change
BASE = {"lr": 3e-4, "gamma": 0.95, "entropy": 0.01, "hidden": [128, 128], "reward_weights": {}}
CONFIGS = {
    "base": {},
    "low_lr": {"lr": 1e-4},
    "co2_focus": {"reward_weights": {"waiting_time": 0.15, "queue_length": 0.15,
                                     "co2_rate": 0.5, "pollution": 0.2}},
}


def build_algorithm(settings, workers, batch_size, seed, scenarios=None):
    env_config = {"reward_weights": settings["reward_weights"],
                  "scenarios": scenarios or demand.TRAIN}
    config = (
        PPOConfig()
        .environment(EcoTwinEnv, env_config=env_config)
        .framework("torch")
        .env_runners(num_env_runners=workers)
        .learners(num_learners=0)
        .training(lr=settings["lr"], gamma=settings["gamma"], lambda_=0.95,
                  entropy_coeff=settings["entropy"], clip_param=0.2, grad_clip=0.5,
                  vf_clip_param=100.0, train_batch_size_per_learner=batch_size,
                  minibatch_size=min(256, batch_size), num_epochs=10)
        .rl_module(model_config=DefaultModelConfig(
            fcnet_hiddens=settings["hidden"], fcnet_activation="tanh", vf_share_layers=False))
        .debugging(seed=seed, log_level="ERROR")
    )
    return config.build_algo()


def export_policy(algorithm) -> Policy:
    """Copy the actor network out of RLlib."""
    state = {k: v.detach().cpu().numpy().copy()
             for k, v in algorithm.get_module().state_dict().items()}
    prefixes = [k[:-len(".weight")] for k in state
                if k.endswith(".weight") and k.startswith(("encoder.actor_encoder.", "pi."))]
    return Policy([(state[f"{p}.weight"], state[f"{p}.bias"]) for p in prefixes])


def train(name, iterations, workers, batch_size, eval_every, seed):
    settings = {**BASE, **CONFIGS[name]}
    run_dir = CHECKPOINT_DIR / name
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True)
    demand.prepare(demand.TRAIN + demand.VALIDATION)

    env = EcoTwinEnv({"track_metrics": True})
    reference = average(evaluate(env, demand.VALIDATION, fixed_green=30))
    algorithm = build_algorithm(settings, workers, batch_size, seed)
    history, best, started = [], float("inf"), time.time()
    try:
        for iteration in range(1, iterations + 1):
            result = algorithm.train()["env_runners"]
            row = {"iteration": iteration,
                   "env_steps": int(result["num_env_steps_sampled_lifetime"]),
                   "episode_reward": round(float(result.get("episode_return_mean", np.nan)), 3),
                   "validation_score": ""}
            if iteration % eval_every == 0 or iteration == iterations:
                policy = export_policy(algorithm)
                validation = average(evaluate(env, demand.VALIDATION, policy))
                row["validation_score"] = round(score(validation, reference), 4)
                if row["validation_score"] < best:
                    best = row["validation_score"]
                    policy.save(run_dir)
                    algorithm.save_to_path(str(run_dir / "rllib"))
                    (run_dir / "model_info.json").write_text(json.dumps({
                        "config_name": name, "settings": settings, "seed": seed,
                        "iteration": iteration, "env_steps": row["env_steps"],
                        "trained_at": datetime.now().isoformat(timespec="seconds"),
                        "validation_score": best,
                        "validation_score_meaning":
                            "mean ratio to 30 s fixed-time control, lower is better",
                        "validation_ppo": validation, "validation_fixed_30s": reference,
                    }, indent=2), encoding="utf-8")
            history.append(row)
            print(f"[{name}] {iteration}/{iterations} steps={row['env_steps']} "
                  f"reward={row['episode_reward']} val={row['validation_score']} "
                  f"{time.time() - started:.0f}s", flush=True)
            with open(run_dir / "history.csv", "w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=list(row))
                writer.writeheader()
                writer.writerows(history)
    finally:
        algorithm.stop()
        env.close()


def select_best():
    """Compare all finished runs and publish the best one to checkpoints/best."""
    runs = {}
    for name in CONFIGS:
        path = CHECKPOINT_DIR / name / "model_info.json"
        if path.is_file():
            runs[name] = json.loads(path.read_text(encoding="utf-8"))
    if not runs:
        raise SystemExit("No finished training runs found")
    winner = min(runs, key=lambda name: runs[name]["validation_score"])
    shutil.rmtree(BEST_DIR, ignore_errors=True)
    shutil.copytree(CHECKPOINT_DIR / winner, BEST_DIR)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "config_comparison.json").write_text(
        json.dumps({"selected": winner, "runs": runs}, indent=2), encoding="utf-8")
    histories = {}
    for name in runs:
        source = CHECKPOINT_DIR / name / "history.csv"
        shutil.copy(source, RESULTS_DIR / f"history_{name}.csv")
        with open(source, encoding="utf-8") as file:
            histories[name] = list(csv.DictReader(file))
    from plots import plot_learning
    plot_learning(histories, RESULTS_DIR / "learning_curves.png")
    for name, info in sorted(runs.items(), key=lambda item: item[1]["validation_score"]):
        print(f"{name:<12} validation score {info['validation_score']} "
              f"(iteration {info['iteration']}){'  <- selected' if name == winner else ''}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", choices=CONFIGS, default="base")
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4, help="parallel SUMO processes")
    parser.add_argument("--batch-size", type=int, default=4000)
    parser.add_argument("--eval-every", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--select", action="store_true")
    args = parser.parse_args()
    if args.select:
        select_best()
    else:
        train(args.config, args.iterations, args.workers, args.batch_size,
              args.eval_every, args.seed)


if __name__ == "__main__":
    main()
