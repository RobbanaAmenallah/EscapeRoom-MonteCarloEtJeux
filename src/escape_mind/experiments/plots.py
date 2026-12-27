"""Graphiques tracés à partir des CSV réellement enregistrés.

    python -m escape_mind.experiments.plots --input results/ia

Matplotlib n'est nécessaire que pour ce module.
"""

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from escape_mind.config import CONFIGS  # noqa: E402
from escape_mind.experiments.comparison import DEFAULT_OUTPUT, EXPERIMENTS, group  # noqa: E402
from escape_mind.experiments.metrics import Summary, read_records, summarize  # noqa: E402

#: Couleurs attribuées dans un ordre fixe, distinguables par les daltoniens.
COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600")
TEXT, MUTED, GRID = "#191919", "#666666", "#e4e4e4"


def _style(axis, title: str, subtitle: str) -> None:
    axis.set_title(title, loc="left", fontsize=13, color=TEXT, fontweight="bold", pad=26)
    axis.text(0, 1.03, subtitle, transform=axis.transAxes, fontsize=9.5, color=MUTED)
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(colors=MUTED, length=0)
    axis.set_axisbelow(True)


def _save(figure, path: Path) -> Path:
    figure.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    return path


def _horizontal_bars(
    summaries: dict[str, Summary], value: Callable[[Summary], float | None], label, title, subtitle,
    path: Path, limit: float | None = None, interval: bool = False,
) -> Path:
    """Une série : une seule couleur, valeur écrite au bout de chaque barre."""
    names = list(summaries)
    figure, axis = plt.subplots(figsize=(7.6, 0.9 + 0.55 * len(names)))
    longest = max((value(s) or 0) for s in summaries.values()) or 1
    end = limit or 1.18 * longest
    for row, name in enumerate(names):
        summary = summaries[name]
        amount = value(summary)
        if amount is None:
            axis.text(0.01 * end, row, "aucune victoire", va="center", fontsize=10, color=MUTED)
            continue
        axis.barh(row, amount, height=0.42, color=COLORS[0])
        tip = amount
        if interval:
            axis.plot([summary.low, summary.high], [row, row], color=TEXT, linewidth=1.2)
            tip = max(amount, summary.high)
        axis.text(tip + 0.015 * end, row, label(amount), va="center", fontsize=10, color=TEXT)
    axis.set_yticks(range(len(names)), names, color=TEXT, fontsize=10)
    axis.set_ylim(len(names) - 0.5, -0.5)
    axis.set_xlim(0, end)
    axis.xaxis.grid(True, color=GRID, linewidth=0.8)
    if limit == 1.12:
        axis.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0 %", "25 %", "50 %", "75 %", "100 %"])
    _style(axis, title, subtitle)
    return _save(figure, path)


def _percent(value: float) -> str:
    return f"{100 * value:.0f} %"


def _games(summaries: Sequence[Summary]) -> str:
    counts = {s.games for s in summaries}
    return f"{min(counts)} parties" if len(counts) == 1 else f"{min(counts)} à {max(counts)} parties"


def win_rate_by_difficulty(groups, specs, difficulties, path: Path) -> Path:
    figure, axis = plt.subplots(figsize=(8.4, 4.2))
    width = 0.19
    played = []
    for index, spec in enumerate(specs):
        for column, difficulty in enumerate(difficulties):
            records = groups.get((difficulty.value, spec.label))
            if not records:
                continue
            summary = summarize(records)
            played.append(summary)
            x = column + (index - (len(specs) - 1) / 2) * (width + 0.02)
            axis.bar(
                x, summary.win_rate, width, color=COLORS[index],
                label=spec.label if column == 0 else None,
            )
            axis.plot([x, x], [summary.low, summary.high], color=TEXT, linewidth=1.1)
            axis.text(
                x, summary.high + 0.015, _percent(summary.win_rate), ha="center", fontsize=8.5, color=TEXT
            )
    axis.set_xticks(range(len(difficulties)), [CONFIGS[d].name for d in difficulties], color=TEXT)
    axis.set_yticks([0, 0.25, 0.5, 0.75, 1], ["0 %", "25 %", "50 %", "75 %", "100 %"])
    axis.set_ylim(0, 1.1)
    axis.yaxis.grid(True, color=GRID, linewidth=0.8)
    _style(axis, "Taux de victoire par difficulté",
           f"{_games(played)} par agent et par niveau, mêmes graines. Trait : IC à 95 %.")
    axis.legend(
        loc="upper center", bbox_to_anchor=(0.5, -0.09), ncols=4, frameon=False, fontsize=9.5,
        labelcolor=TEXT,
    )
    return _save(figure, path)


def plot_all(source: Path, target: Path) -> list[Path]:
    """Trace un graphique par CSV présent ; les expériences non réalisées sont ignorées."""
    target.mkdir(parents=True, exist_ok=True)
    files = []
    for name, (question, specs, difficulties) in EXPERIMENTS.items():
        csv_path = source / f"{name}.csv"
        if not csv_path.exists():
            continue
        groups = group(read_records(csv_path))
        if name == "agents":
            files.append(
                win_rate_by_difficulty(groups, specs, difficulties, target / "victoires_par_difficulte.png")
            )
        level = difficulties[len(difficulties) // 2]
        summaries = {
            spec.label: summarize(groups[level.value, spec.label])
            for spec in specs if groups.get((level.value, spec.label))
        }
        if not summaries:
            continue
        base = f"Niveau {CONFIGS[level].name}, {_games(list(summaries.values()))} par ligne, mêmes graines."
        if name != "agents":  # déjà montré, pour les trois niveaux, par le graphique précédent
            title = f"Taux de victoire : {question[0].lower()}{question[1:]}"
            files.append(_horizontal_bars(
                summaries, lambda s: s.win_rate, _percent, title,
                f"{base} Trait : IC à 95 %.", target / f"{name}_victoires.png", 1.12, True,
            ))
        if name in ("agents", "budget"):
            files.append(_horizontal_bars(
                summaries, lambda s: s.mean_decision_ms, lambda v: f"{v:.0f} ms" if v >= 1 else "< 1 ms",
                "Temps moyen de décision", base, target / f"{name}_temps.png",
            ))
        if name == "agents":
            files.append(_horizontal_bars(
                summaries, lambda s: s.energy_when_won, lambda v: f"{v:.0f}",
                "Énergie restante moyenne lors des victoires", base, target / f"{name}_energie.png",
            ))
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, help="par défaut : le dossier des CSV")
    arguments = parser.parse_args()
    files = plot_all(arguments.input, arguments.output or arguments.input)
    print("\n".join(map(str, files)) or f"Aucun CSV dans {arguments.input}.")


if __name__ == "__main__":
    main()
