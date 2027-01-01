# EcoTwin reinforcement learning backend

A PPO agent that controls the traffic lights of the SUMO city to reduce waiting,
congestion and CO2.

## Results

Average over 15 unseen traffic scenarios (low, medium and high demand, 590 s each):

| Controller | Waiting (s) | Queue | CO2 (kg) | Travel time (s) | Reward |
|---|---|---|---|---|---|
| Fixed 30 s (project baseline) | 3.22 | 15.2 | 70.0 | 89.4 | -121.6 |
| Fixed 20 s | 2.09 | 12.9 | 68.9 | 86.4 | -102.5 |
| Fixed 10 s | 0.82 | 7.8 | 64.2 | 77.5 | -71.6 |
| Fixed 5 s | **0.42** | **5.9** | 63.6 | 75.3 | **-61.3** |
| Longest queue rule | 0.68 | 6.8 | 63.5 | 75.9 | -66.8 |
| PPO agent | 0.57 | 6.1 | **62.5** | **74.2** | -63.0 |

![Controller comparison](../results/rl/comparison.png)

Against the 30 s baseline, PPO cuts waiting by 82%, queues by 60%, CO2 by 11% and travel
time by 17%. **Most of that gain comes from switching quickly, not from reacting to traffic.**
When it is free to switch, the agent does so about 90% of the time, and a fixed 5 s cycle
performs about as well: PPO is 1.7% better on CO2 and 1.4% better on travel time, but has
34% more waiting and a slightly lower reward. On the official demand, fixed 5 s is better on
every metric.

The likely reasons are the 5 s minimum green, which is shorter than real roads use, and a small
network whose traffic is evenly spread, so there is little for a reactive controller to exploit.
Next step: retrain with a realistic minimum green and uneven, changing demand.

Three configurations were compared on validation traffic (mean ratio to fixed 30 s, lower is
better): `base` 0.584 (selected), `co2_focus` 0.587, `low_lr` 0.595. These differences are
small and come from one training seed each.

## How it works

Every 5 simulated seconds the agent observes all four intersections and picks one
action for each. SUMO runs for 5 seconds, and the agent is rewarded for the
traffic that results.

| RL concept | Here | File |
|---|---|---|
| Environment | SUMO 2x2 grid, 590 s per episode | `rl_environment.py` |
| Observation | 18 values in [0, 1] per intersection: vehicles, queue and waiting time per approach, CO2 rate, local pollution, signal state | `observation.py` |
| Action | per intersection: 0 = north-south green, 1 = east-west green, 2 = extend current green | `action_space.py` |
| Reward | `-(0.3*W + 0.3*Q + 0.3*E + 0.1*P)`: waiting, queue, CO2 rate, local pollution | `reward_function.py` |
| Policy | neural network, two layers of 128 units, trained with PPO | `train_ppo.py` |

- **Safety:** the agent cannot set unsafe signals. `SignalController` always inserts
  3 s of yellow and keeps every green between 5 s and about 60 s.
- **Reward scaling:** each term is divided by its average under 30 s fixed-time
  control. A fixed-time step therefore scores about -1, and the weights are comparable.
- **Local pollution** is a decaying sum of emissions near an intersection. It is an
  emission-intensity estimate, not atmospheric dispersion.
- **Failures:** out-of-range actions become "extend" and are counted in
  `info["invalid_actions"]`. If SUMO crashes, the episode ends with
  `info["simulation_error"]` and the next `reset()` starts a new SUMO.

## Setup (Windows, Python 3.12)

Create the virtual environment in a short path. Ray has deeply nested files that can
exceed the Windows path limit inside this repository.

    py -3.12 -m venv D:\venvs\ecotwin
    D:\venvs\ecotwin\Scripts\Activate.ps1
    cd backend
    pip install -r requirements-rl.txt

The road network belongs to the simulation module (`kishore_core`). Until that branch
is merged, check it out next to this repository, from the repository root:

    git worktree add --detach ../ecotwin_sim origin/kishore_core

Any other location works by setting `ECOTWIN_SUMO_DIR` to the `sumo_network` folder.

## Commands (run inside `backend`)

    python evaluate_model.py --quick                     # trained agent vs fixed-time, official demand
    python evaluate_model.py                             # full evaluation, writes results/rl
    python run_live_agent.py                             # watch the agent in sumo-gui
    python train_ppo.py --config base --iterations 70    # train one configuration
    python train_ppo.py --select                         # publish the best run to checkpoints/best
    python -m pytest tests/test_rl_units.py tests/test_rl_environment.py

Configurations are defined in `CONFIGS` in `train_ppo.py`.

## Integration with the simulation (for Kishore)

`SignalAgent` works on the running `traci` connection. It needs NumPy and Gymnasium,
but not Ray or Torch.

```python
import traci
from model_loader import SignalAgent

ctrl.start()
self._apply_fixed_time()          # still needed for the outer signals
agent = SignalAgent(traci)        # loads checkpoints/best

# in the simulation loop
actions = agent.before_step()     # {"A0": "NS_GREEN", "A1": "EXTEND", ...}
ctrl.step()
agent.after_step()
```

In `SimulationManager`: set `MODES["rl"] = True`, create the agent in `start()` when
`mode == "rl"`, and wrap `self._ctrl.step()` in `_run()` as above. Call the agent only
from the worker thread. The step length must stay 1 s, and nothing else may change
the phases of A0, A1, B0 and B1.

For the decision alone, `Policy.load()(observation)` returns one action per intersection
in the order A0, A1, B0, B1.

If the network layout changes, the agent must be retrained.

## Evaluation method

- Training, validation and test traffic use different random seeds. The checkpoint is
  chosen on validation traffic; the reported numbers come from test traffic and from the
  official demand, neither of which was used for training or selection.
- Fixed-time control and PPO run in the same environment with the same metrics. The
  30 s baseline reproduces `results/baseline/fixed_g30_summary.json` exactly, and a test
  checks this.
- `longest_queue` is a simple rule that gives green to the longer queue. It shows how much
  of the improvement comes from reacting to traffic at all.

## Known limits

- The agent is trained for this 2x2 network only.
- Travel time counts completed trips only; unfinished vehicles are reported separately.
- The outer road ends (`top0`, `left1`, ...) have their own fixed signals in the network
  file. They briefly stop vehicles leaving the city in every control mode, and the agent
  does not control them.
