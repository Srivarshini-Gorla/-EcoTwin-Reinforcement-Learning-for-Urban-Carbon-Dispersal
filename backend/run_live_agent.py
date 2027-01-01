"""Watch the trained agent control the city, using the same interface as the live API.

    python run_live_agent.py                       sumo-gui, official demand
    python run_live_agent.py --no-gui              print the metrics only
    python run_live_agent.py --scenario high:9000  another demand scenario
"""
import argparse

import demand
from action_space import apply_fixed_time
from config import BEST_DIR, EPISODE_SECONDS
from metrics import EpisodeMetrics
from model_loader import Policy, SignalAgent
from sumo_session import SumoSession


def run(scenario=demand.OFFICIAL, model=BEST_DIR, gui=True) -> dict:
    policy = Policy.load(model)
    session = SumoSession(gui=gui)
    conn = session.start(demand.route_files(scenario))
    try:
        apply_fixed_time(conn)  # for the outer signals the agent does not control
        agent = SignalAgent(conn, policy)
        metrics = EpisodeMetrics(conn)
        for second in range(EPISODE_SECONDS):
            actions = agent.before_step()
            conn.simulationStep()
            agent.after_step()
            metrics.after_step()
            if second % 60 == 0:
                print(f"{second:>4} s  {actions}")
        return metrics.summary()
    finally:
        session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default=demand.OFFICIAL)
    parser.add_argument("--model", default=str(BEST_DIR))
    parser.add_argument("--no-gui", action="store_true")
    args = parser.parse_args()
    for key, value in run(args.scenario, args.model, not args.no_gui).items():
        print(f"{key}: {value}")
