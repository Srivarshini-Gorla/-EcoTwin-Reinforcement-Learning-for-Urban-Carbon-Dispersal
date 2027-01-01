"""Static charts for the evaluation report."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#a6a6a6"
LABELS = {"fixed_5s": "Fixed 5 s", "fixed_10s": "Fixed 10 s", "fixed_20s": "Fixed 20 s", "fixed_30s": "Fixed 30 s", "fixed_40s": "Fixed 40 s",
          "longest_queue": "Longest queue", "ppo": "PPO agent"}


def _style(ax, title, grid_axis="y"):
    ax.set_title(title, loc="left", fontsize=10, color=INK)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path):
    fig.savefig(path, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def plot_comparison(results, path):
    """One panel per metric; the PPO agent is highlighted."""
    panels = [("avg_waiting_time_s", "Average waiting time (s)", 1, "{:.2f}"),
              ("avg_queue_length", "Average queue (vehicles)", 1, "{:.1f}"),
              ("total_co2_g", "Total CO2 (kg)", 1000, "{:.1f}"),
              ("avg_travel_time_s", "Average travel time (s)", 1, "{:.1f}")]
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    names = list(results)[::-1]
    for ax, (key, title, divisor, form) in zip(axes.flat, panels):
        values = [results[name][key] / divisor for name in names]
        bars = ax.barh([LABELS[n] for n in names], values, height=0.55,
                       color=[BLUE if n == "ppo" else GRAY for n in names])
        ax.bar_label(bars, labels=[form.format(v) for v in values], padding=4,
                     fontsize=9, color=INK)
        ax.set_xlim(0, max(values) * 1.15)
        _style(ax, title, grid_axis=None)
        ax.set_xticks([])
    fig.suptitle("Signal control on unseen traffic (lower is better)", x=0.01, ha="left",
                 fontsize=12, color=INK)
    _save(fig, path)


def plot_timeline(timelines, path):
    """Queue and cumulative CO2 over one episode of the official demand."""
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, layout="constrained")
    for (name, rows), color in zip(timelines.items(), (ORANGE, BLUE)):
        time = [r[0] for r in rows]
        queue = [r[3] for r in rows]
        smooth = [sum(queue[max(0, i - 29):i + 1]) / len(queue[max(0, i - 29):i + 1])
                  for i in range(len(queue))]
        axes[0].plot(time, smooth, color=color, linewidth=2, label=LABELS[name])
        axes[1].plot(time, [r[4] / 1000 for r in rows], color=color, linewidth=2)
    _style(axes[0], "Stopped vehicles (30 s moving average)")
    _style(axes[1], "Cumulative CO2 (kg)")
    axes[1].set_xlabel("Simulation time (s)", color=MUTED, fontsize=9)
    axes[0].legend(frameon=False, fontsize=9, labelcolor=MUTED, loc="upper left")
    _save(fig, path)


def plot_learning(histories, path):
    """Validation score per training configuration."""
    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    for (name, rows), color in zip(histories.items(), (BLUE, ORANGE, AQUA)):
        points = [(int(r["env_steps"]), float(r["validation_score"]))
                  for r in rows if r["validation_score"]]
        ax.plot(*zip(*points), color=color, linewidth=2, label=name)
    ax.axhline(1.0, color=MUTED, linewidth=1.5, dashes=(6, 4))
    ax.text(ax.get_xlim()[1], 1.0, "Fixed 30 s = 1.0", color=MUTED, fontsize=9,
            ha="right", va="bottom")
    _style(ax, "Validation score during training (ratio to fixed-time, lower is better)")
    ax.set_xlabel("Agent decisions trained on", color=MUTED, fontsize=9)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x / 1000:.0f}K" if x else "0")
    ax.legend(frameon=False, fontsize=9, labelcolor=MUTED)
    _save(fig, path)
