import json
from io import BytesIO
from IPython.display import display, HTML, Image
from matplotlib.ticker import StrMethodFormatter, PercentFormatter
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.metrics import precision_recall_curve
from common import OUT, Y, Z, read

GREEN = "#06735e"
INK = "#153c35"
OCHRE = "#bd6b2c"
SAGE = "#89ae9e"
plt.rcParams.update(
    {
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.spines.bottom": False,
        "text.color": INK,
        "axes.titlecolor": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": "#e3ebe5",
        "axes.titlelocation": "left",
        "axes.titleweight": "bold",
        "axes.titlepad": 14,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "axes.labelpad": 9,
    }
)


def show(df, precision=4):
    def value(x):
        if pd.isna(x):
            return "—"
        if isinstance(x, (float, np.floating)):
            return f"{x:,.{precision}f}"
        if isinstance(x, (int, np.integer)):
            return f"{x:,}"
        return str(x)

    markup = (
        df.map(value)
        .rename(columns=lambda c: str(c).replace("_", " "))
        .to_html(index=False, escape=True, classes="field", border=0)
    )
    display(
        HTML(
            """<style>.field{background:white;color:#153c35;font:13px/1.45 system-ui;border-collapse:collapse;white-space:nowrap}.field td,.field th{padding:7px 11px;text-align:right;border-bottom:1px solid #dce6de}.field th{background:#103f37;color:white}.field tr:nth-child(even){background:#f1f6f1}.field td:first-child,.field th:first-child{text-align:left}</style><div style="overflow:auto">"""
            + markup
            + "</div>"
        )
    )


def panel():
    return plt.subplots(1, 2, figsize=(10.6, 3.6), layout="constrained")


def finish(fig):
    output = BytesIO()
    fig.savefig(output, format="png", dpi=136, bbox_inches="tight")
    plt.close(fig)
    display(Image(data=output.getvalue(), width=960))


def bars(ax, labels, values, title, unit, color=GREEN):
    ax.barh(list(labels), values, height=0.57, color=color)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set(title=title, xlabel=unit)


def quality(eligible):
    fig, a = panel()
    x = read("disposition.csv").iloc[1:]
    bars(a[0], x.disposition, x.objects, "What left the decision view?", "Delivered objects", OCHRE)
    a[0].xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    per_plot = eligible.groupby("plot_id").size().value_counts().sort_index()
    a[1].bar(per_plot.index, per_plot, color=GREEN)
    a[1].set(
        title="Repeated plots retain their histories",
        xlabel="Eligible visits per plot",
        ylabel="Plots",
    )
    finish(fig)


def groups(f):
    fig, a = panel()
    for (name, v), color in zip(f.groupby("segment"), [OCHRE, GREEN, "#83939e"]):
        s = v.dropna(subset=["canopy_index_mean3", "soil_moisture_pct_mean3"]).sample(
            1200, random_state=404
        )
        a[0].scatter(
            s.soil_moisture_pct_mean3, s.canopy_index_mean3, s=5, alpha=0.4, color=color, label=name
        )
    a[0].set(
        title="Operating conditions overlap",
        xlabel="Prior moisture mean (%)",
        ylabel="Prior canopy mean",
    )
    a[0].legend(frameon=False, markerscale=3)
    x = read("cluster_diagnostics.csv")
    a[1].plot(x.k, x.mean_ARI, "o-", color=GREEN, label="Mean stability")
    a[1].plot(x.k, x.worst_ARI, "o--", color=OCHRE, label="Worst refit")
    a[1].set(
        xticks=x.k,
        title="Stability across five refits",
        xlabel="Cluster count",
        ylabel="Adjusted Rand index",
        ylim=(0.92, 1),
    )
    a[1].legend(frameon=False)
    finish(fig)


def diagnostics(pred):
    sel = json.loads((OUT / "model_selection.json").read_text())["selected_model"]
    fig, a = panel()
    palette = [("A", SAGE), ("B", "#529b82"), ("D", OCHRE), ("HGB-B", GREEN), ("HGB-D", INK)]
    for name, color in palette:
        if name not in pred:
            continue
        x = pred[name].query("split=='temporal'").dropna(subset=[Y])
        precision, recall, _ = precision_recall_curve(x[Y], x.risk)
        a[0].plot(recall, precision, color=color, lw=1.35, label=name)
        observed, mean = calibration_curve(x[Y], x.risk, n_bins=12, strategy="quantile")
        a[1].plot(mean, observed, "o-", color=color, ms=3)
    a[0].axhline(x[Y].mean(), color=INK, ls="--", lw=1)
    a[0].set(
        title="Forward precision and recall", xlabel="Recall", ylabel="Precision", ylim=(0, 1.02)
    )
    a[0].legend(frameon=False, ncol=2)
    a[1].plot([0, 0.5], [0, 0.5], ls="--", color=SAGE)
    a[1].set(
        title="Calibration by risk quantile",
        xlabel="Predicted probability",
        ylabel="Observed frequency",
    )
    finish(fig)
    v = pred[sel].query("split=='temporal'").copy()
    fig, a = panel()
    a[0].hexbin(v.loss, v[Z] - v.loss, gridsize=45, cmap="viridis", bins="log", mincnt=1)
    a[0].axhline(0, ls="--", color=OCHRE)
    a[0].set(
        title="Large losses vs expected loss",
        xlabel="Expected loss (%)",
        ylabel="Observed minus expected (points)",
    )
    s = read("comparison.csv").query("split=='temporal'").set_index("model")
    bars(
        a[1],
        ["Marginal 90%", "Wider 97.5%", "Cond. Event 90%"],
        [
            s.loc[sel, "severe_coverage"],
            s.loc[sel, "severe_watch"],
            s.loc[sel, "cond_severe_coverage"],
        ],
        f"Severe-loss coverage (>=20%, {sel})",
        "Share of severe cases",
        [OCHRE, SAGE, GREEN],
    )
    a[1].xaxis.set_major_formatter(PercentFormatter(1))
    a[1].set_xlim(0, 1)
    finish(fig)


def costs(c, s):
    fig, a = panel()
    v = c[c.scope.eq("Forward")]
    bars(
        a[0],
        v.strategy,
        v.accounted_cost / 1000,
        "Daily policies over 21 days",
        "Accounted cost (thousand units)",
        [SAGE, SAGE, INK, SAGE, GREEN],
    )
    a[1].plot(s.greener_found, s.captured, "o-", color=GREEN)
    for row in s.itertuples():
        a[1].annotate(
            f"{row.floor_fraction:.1%}",
            (row.greener_found, row.captured),
            xytext=(4, 6),
            textcoords="offset points",
        )
    a[1].margins(0.14, 0.18)
    a[1].set(
        title="The cost of broader coverage",
        xlabel="Greener events found",
        ylabel="All known events found",
    )
    finish(fig)


def failures(tests):
    sel = json.loads((OUT / "model_selection.json").read_text())["selected_model"]
    fig, a = panel()
    v = tests[tests.model.eq(sel) & tests.family.isin(["Sensor", "Sensor+Patch", "History"])]
    labels = [
        s.replace("soil_moisture_pct", "moisture")
        .replace("air_temperature_c", "temperature")
        .replace("rainfall_mm", "rain")
        .replace(" (valid-patch rows)", " (patch)")
        for s in v.scenario
    ]
    bars(
        a[0],
        labels,
        v.mean_abs_shift * 100,
        f"Risk response to input loss ({sel})",
        "Mean absolute shift (points)",
        OCHRE,
    )
    r = read("runtime.csv")
    a[1].barh(r.model, r.fit_s, color=GREEN, label="Fit and calibrate")
    a[1].barh(r.model, r.infer_s, left=r.fit_s, color=INK, label="Score")
    a[1].set(title="Compute cost by configuration", xlabel="Seconds")
    a[1].legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2)
    finish(fig)
