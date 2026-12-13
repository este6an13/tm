import matplotlib.pyplot as plt
from numpy import argsort, clip, concatenate, cumsum, inf, median, percentile
from numpy.random import default_rng
from pandas import Index
from scipy.cluster.hierarchy import dendrogram
from scipy.spatial.distance import pdist, squareform

from src.eda.artifacts import tables
from src.eda.artifacts.load import load_sg_r_ci_tables
from src.eda.artifacts.utils import record_artifact
from src.eda.utils import (
    TIME_SERIES_PREFIX_COLS,
    get_station_details,
    station_time_series,
)
from src.utils.day_types import DAY_TYPES
from src.utils.plotting import DAY_TYPES_COLORS, MONTHS_COLORS, WD_COLORS
from src.utils.seeds import GENERIC_SEED
from src.utils.times import time_int_to_minutes

rng_plot = default_rng(GENERIC_SEED)


# transform time_int to time representation: 445 -> 04:45
def time_int_to_str(time_int: int) -> str:
    return f"{(time_int // 100):02d}:{(time_int % 100):02d}"


# in time int format: 400, 415, 430, ...
def time_min_cols(columns: Index, direction="ins"):
    prefix = {"ins": "ti_", "outs": "to_"}
    time_cols = sorted(
        [
            int(c.replace(prefix[direction], ""))
            for c in list(columns)
            if c.startswith(prefix[direction])
        ]
    )
    return time_cols


def get_time_cols(columns: Index, direction: str):
    prefix = {"ins": "ti_", "outs": "to_"}
    return [
        prefix[direction] + str(c)
        for c in sorted(time_min_cols(columns, direction), key=time_int_to_minutes)
    ]


def _make_sg_profile_plot(
    time_cols, ins_curves, outs_curves, station_id, station_code, station_name
):
    fig, (ax_in, ax_out) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)

    X = list(map(time_int_to_minutes, time_cols))

    for ax, curves, ylabel in (
        (ax_in, ins_curves, "check-ins per 15 min"),
        (ax_out, outs_curves, "check-outs per 15 min"),
    ):
        for day_type in DAY_TYPES:
            med, q25, q75, n = curves[day_type]
            color = DAY_TYPES_COLORS[day_type]
            label = f"{day_type} (n={n})"
            ax.fill_between(
                X,
                q25,
                q75,
                color=color,
                alpha=0.2,
                linewidth=0,
                label=f"{label} envelope",
            )
            ax.plot(X, med, color=color, marker="o", lw=2, markersize=4, label=label)

        ax.set_ylabel(ylabel, fontsize=12)
        ax.grid(True, alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)

    ax_range = range(time_cols[0] - time_cols[0] % 100, time_cols[-1] + 1, 100)
    ax_out.set_xticks(list(map(time_int_to_minutes, ax_range)))
    ax_out.set_xticklabels(list(map(time_int_to_str, ax_range)))
    ax_out.set_xlabel("time of day")
    ax_out.tick_params(rotation=45, rotation_mode="xtick")

    fig.suptitle(
        f"Daily demand profiles by day type: {station_id}:{station_code} - {station_name}",
        fontsize=14,
        fontweight="bold",
    )
    ax_in.set_title("Check-ins", fontsize=11, loc="left")
    ax_out.set_title("Check-outs", fontsize=11, loc="left")

    fig.text(
        0.5,
        0.945,
        "median and interquartile range across days",
        ha="center",
        fontsize=10,
        color="0.4",
    )

    ax_in.legend(frameon=False)
    fig.tight_layout()

    return fig


# 1 plot per station (2 panels: ins/outs), 3 curves (1 per day type)
def sg_profile_plot(station_df, params_str, params_hash):
    station_id, station_code, station_name = get_station_details(station_df)

    # time_cols will define the horizontal axis
    time_cols = time_min_cols(station_df.columns)

    # extract time series per station
    ti_series_df, to_series_df = station_time_series(station_df)

    # compute data to plot: envelopes
    # check-ins
    ti_curves = {}
    ti_g_groups = ti_series_df.groupby("day_type")
    for day_type, ti_g_group in ti_g_groups:
        ti_g_group_matrix = ti_g_group.drop(columns=TIME_SERIES_PREFIX_COLS).values
        med = median(ti_g_group_matrix, axis=0)
        q25, q75 = percentile(ti_g_group_matrix, [25, 75], axis=0)
        n = ti_g_group_matrix.shape[0]
        ti_curves[day_type] = (med, q25, q75, n)

    # check-outs
    to_curves = {}
    to_g_groups = to_series_df.groupby("day_type")
    for day_type, to_g_group in to_g_groups:
        to_g_group_matrix = to_g_group.drop(columns=TIME_SERIES_PREFIX_COLS).values
        med = median(to_g_group_matrix, axis=0)
        q25, q75 = percentile(to_g_group_matrix, [25, 75], axis=0)
        n = to_g_group_matrix.shape[0]
        to_curves[day_type] = (med, q25, q75, n)

    # generate plot
    fig = _make_sg_profile_plot(
        time_cols, ti_curves, to_curves, station_id, station_code, station_name
    )

    # persist artifact
    fig.savefig(
        f"artifacts/eda/day_type/{params_hash[:7]}_{station_id}_sg_profile_plot.jpg",
        dpi=200,
        bbox_inches="tight",
    )
    record_artifact(f"{station_id}_sg_profile_plot", params_str, params_hash)


def _make_sg_r_ci_plot(df, order, pos):
    fig, axes = plt.subplots(
        2,
        len(DAY_TYPES),
        figsize=(12, 2 + 0.28 * len(order)),
        sharex=True,
        sharey=True,
        layout="constrained",
    )

    # first check-ins, then check-outs
    for row, direction in enumerate(("ins", "outs")):
        # per day type
        for col, day_type in enumerate(DAY_TYPES):
            ax = axes[row, col]
            # one panel per (direction, day_type) combination
            panel = df[(df.day_type == day_type) & (df.direction == direction)]

            ax.axvline(1.0, ls="--", lw=1, color="red", alpha=0.5, zorder=0)

            # a record is a (station, day type) combination
            for r in panel.itertuples():
                # we extract the values/statistics
                y = pos[r.station_name]
                supported = r.q_025 > 1
                color = DAY_TYPES_COLORS[day_type] if supported else "0.35"
                ax.hlines(y, r.q_025, r.q_975, color=color, lw=2)
                ax.plot(r.R_obs, y, "o", ms=5, color=color)

            # presentation
            p = (panel.q_025 > 1).mean()
            ax.text(
                0.97,
                0.02,
                f"p = {p:.2f}",
                transform=ax.transAxes,
                ha="right",
                va="bottom",
                fontsize=9,
                color="0.4",
            )

            if row == 0:
                ax.set_title(day_type)
            ax.spines[["top", "right"]].set_visible(False)

    # more presentation
    axes[0, 0].set_yticks(range(len(order)))
    axes[0, 0].set_yticklabels(order, fontsize=8)
    axes[1, 0].set_yticklabels(order, fontsize=8)
    axes[0, 0].invert_yaxis()

    for col in range(len(DAY_TYPES)):
        axes[1, col].set_xlabel("R = between / within")

    axes[0, 0].set_ylabel("check-ins")
    axes[1, 0].set_ylabel("check-outs")

    fig.suptitle("Day-type separation by station", fontsize=14, fontweight="bold")

    return fig


def sg_r_ci_plot(params_str, params_hash):
    df = load_sg_r_ci_tables(params_hash)

    # prepare prerrequisites for plot: order of stations and pos indexes
    ref = df[(df.day_type == "WD") & (df.direction == "ins")]
    # we just want to show one CI per station in desc order, in each panel
    order = ref.sort_values("R_obs", ascending=False)["station_name"].tolist()
    pos = {name: i for i, name in enumerate(order)}

    # make plot
    fig = _make_sg_r_ci_plot(df, order, pos)

    # artifact persistence
    fig.savefig(
        f"artifacts/eda/day_type/{params_hash[:7]}_sg_r_ci_plot.jpg",
        dpi=200,
        bbox_inches="tight",
    )
    record_artifact("sg_r_ci_plot", params_str, params_hash)


def sg_dists_clouds_plot(
    station_id,
    station_code,
    station_name,
    params_str,
    params_hash,
    withins,
    betweens,
    direction,
):
    groups = []

    for g in DAY_TYPES:
        groups.append((f"within {g}", withins[g], DAY_TYPES_COLORS[g]))
    for (g1, g2), arr in betweens.items():
        groups.append((f"{g1} ↔ {g2}", arr, "0.45"))

    pos = [0, 1, 2, 4, 5, 6]  # a gap at idx 3 to separate between from within sections

    fig, ax = plt.subplots(figsize=(10, 6), layout="constrained")

    for (_, arr, color), y in zip(groups, pos):
        # cloud plotting
        parts = ax.violinplot(
            arr,
            positions=[y],
            vert=False,
            widths=0.9,
            showextrema=False,
            showmedians=False,
        )
        for body in parts["bodies"]:
            v = body.get_paths()[0].vertices
            v[:, 1] = clip(v[:, 1], y, inf)
            body.set_facecolor(color)
            body.set_alpha(0.5)

        # rain plottinh
        jitter = rng_plot.uniform(-0.13, -0.03, size=len(arr))
        ax.scatter(arr, y + jitter, s=3, color=color, alpha=0.25, linewidths=0)

        # median + IQR interval
        q25, med, q75 = percentile(arr, [25, 50, 75])
        ax.hlines(y - 0.18, q25, q75, color="0.2", lw=2)
        ax.plot(
            med, y - 0.18, "o", ms=4, color="white", markeredgecolor="0.2", zorder=3
        )

    ax.set_yticks(pos)
    ax.set_yticklabels([label for label, _, _ in groups])
    ax.set_xlabel("pairwise Euclidean distance between days")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)

    fig.suptitle(
        f"Within- vs between-day-type distances: {station_code} - {station_name} - {direction}",
        fontsize=13,
        fontweight="bold",
    )
    fig.savefig(
        f"artifacts/eda/day_type/{params_hash[:7]}_{station_id}_sg_dists_clouds_plot_{direction}.jpg",
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    record_artifact(
        f"{station_id}_sg_dists_clouds_plot_{direction}", params_str, params_hash
    )


def _make_sg_dist_matrix(D, bounds, station_id, station_code, station_name, direction):
    fig, ax = plt.subplots(figsize=(8, 7), layout="constrained")
    vmax = percentile(D, 90)  # sets the darkest color to P99
    im = ax.imshow(D, cmap="magma_r", vmin=0, vmax=vmax, interpolation="nearest")

    for b in bounds:
        ax.axhline(b - 0.5, color="white", lw=1.5)
        ax.axvline(b - 0.5, color="white", lw=1.5)

    # day-type labels at each block's midpoint
    # this is just presentation
    edges = [0, *bounds, len(D)]
    centers = [(edges[i] + edges[i + 1]) / 2 - 0.5 for i in range(len(edges) - 1)]
    ax.set_xticks(centers)
    ax.set_xticklabels(DAY_TYPES)
    ax.set_yticks(centers)
    ax.set_yticklabels(DAY_TYPES)
    ax.tick_params(length=0)

    cbar = fig.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label(f"Euclidean distance (clipped at {vmax:.0f})")

    fig.suptitle(
        f"Day-to-day distance matrix: {station_id}:{station_code} - {station_name} - {direction}",
        fontsize=13,
        fontweight="bold",
    )

    return fig


def _make_sm_profile_plot(
    time_cols, ins_curves, outs_curves, station_id, station_code, station_name
):
    fig, (ax_in, ax_out) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)

    X = list(map(time_int_to_minutes, time_cols))

    for ax, curves, ylabel in (
        (ax_in, ins_curves, "check-ins per 15 min"),
        (ax_out, outs_curves, "check-outs per 15 min"),
    ):
        for month in range(1, 13):
            med, _, _, n = curves[month]
            color = MONTHS_COLORS[month]
            label = f"{month} (n={n})"
            """
            ax.fill_between(
                X,
                q25,
                q75,
                color=color,
                alpha=0.2,
                linewidth=0,
                label=f"{label} envelope",
            )
            """
            ax.plot(X, med, color=color, marker="o", lw=2, markersize=4, label=label)

        ax.set_ylabel(ylabel, fontsize=12)
        ax.grid(True, alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)

    ax_range = range(time_cols[0] - time_cols[0] % 100, time_cols[-1] + 1, 100)
    ax_out.set_xticks(list(map(time_int_to_minutes, ax_range)))
    ax_out.set_xticklabels(list(map(time_int_to_str, ax_range)))
    ax_out.set_xlabel("time of day")
    ax_out.tick_params(rotation=45, rotation_mode="xtick")

    fig.suptitle(
        f"Daily demand profiles by month: {station_id}:{station_code} - {station_name}",
        fontsize=14,
        fontweight="bold",
    )
    ax_in.set_title("Check-ins", fontsize=11, loc="left")
    ax_out.set_title("Check-outs", fontsize=11, loc="left")

    fig.text(
        0.5,
        0.945,
        "median and interquartile range across days",
        ha="center",
        fontsize=10,
        color="0.4",
    )

    ax_in.legend(frameon=False)
    fig.tight_layout()

    return fig


def _make_swd_profile_plot(
    time_cols, ins_curves, outs_curves, station_id, station_code, station_name
):
    fig, (ax_in, ax_out) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)

    X = list(map(time_int_to_minutes, time_cols))

    for ax, curves, ylabel in (
        (ax_in, ins_curves, "check-ins per 15 min"),
        (ax_out, outs_curves, "check-outs per 15 min"),
    ):
        for wd in range(5):
            med, q25, q75, n = curves[wd]
            color = WD_COLORS[wd]
            label = f"{wd} (n={n})"
            ax.fill_between(
                X,
                q25,
                q75,
                color=color,
                alpha=0.2,
                linewidth=0,
                label=f"{label} envelope",
            )
            ax.plot(X, med, color=color, marker="o", lw=2, markersize=4, label=label)

        ax.set_ylabel(ylabel, fontsize=12)
        ax.grid(True, alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)

    ax_range = range(time_cols[0] - time_cols[0] % 100, time_cols[-1] + 1, 100)
    ax_out.set_xticks(list(map(time_int_to_minutes, ax_range)))
    ax_out.set_xticklabels(list(map(time_int_to_str, ax_range)))
    ax_out.set_xlabel("time of day")
    ax_out.tick_params(rotation=45, rotation_mode="xtick")

    fig.suptitle(
        f"Daily demand profiles by weekday: {station_id}:{station_code} - {station_name}",
        fontsize=14,
        fontweight="bold",
    )
    ax_in.set_title("Check-ins", fontsize=11, loc="left")
    ax_out.set_title("Check-outs", fontsize=11, loc="left")

    fig.text(
        0.5,
        0.945,
        "median and interquartile range across days",
        ha="center",
        fontsize=10,
        color="0.4",
    )

    ax_in.legend(frameon=False)
    fig.tight_layout()

    return fig


# this detects special dates: Sábado Santo, Halloween, Dec 24,
# some days of the first weeks of January, ...
def compute_sg_dist_matrix_anomalies(bounds, D, dates):
    _sg_dist_matrix_anomalies = []

    edges = [0, *bounds, len(D)]

    for k, g in enumerate(DAY_TYPES):
        # get block limits (square, so bottom left corner works)
        lo, hi = (edges[k], edges[k + 1])
        block = D[lo:hi, lo:hi]
        n = hi - lo  # number of days in this block
        # for each day in block, mean distance to other days of same type
        mean = block.sum(axis=1) / (n - 1)
        med = median(mean)
        for j in argsort(mean)[::-1][:5]:  # indexes of top 5 sorted means desc
            i = lo + j
            # mean[j] is the mean, ratio = mean/med to normalize
            _sg_dist_matrix_anomalies.append(
                (g, dates[i], round(mean[j], 5), round(mean[j] / med, 5))
            )
    return _sg_dist_matrix_anomalies


def sg_dist_matrix(
    t_series_df,
    params_str,
    params_hash,
    station_id,
    station_code,
    station_name,
    direction,
):
    blocks, dates, labels = [], [], []

    cols = get_time_cols(t_series_df, direction)

    for g in DAY_TYPES:
        # we extract the day type subset and sort it by date asc
        sub = t_series_df[t_series_df.day_type == g].sort_values(
            ["year", "month", "day"]
        )

        # each subset matrix is a block
        blocks.append(sub[cols].values)
        # we store the dates as tuples (y, m, d)
        dates.extend(sub[["year", "month", "day"]].apply(tuple, axis=1))
        # we ensure each record will have its day type label
        labels.extend([g] * len(sub))

    # blocks are stacked into one matrix
    stacked = concatenate(blocks, axis=0)
    # we calcaulte de distances matrix of the whole stack
    D = squareform(pdist(stacked, metric="euclidean"))
    # compute the idx of where each block starts
    # it works both horizontally and vertically, since blocks are squared
    bounds = cumsum([len(b) for b in blocks])[:-1]

    fig = _make_sg_dist_matrix(
        D, bounds, station_id, station_code, station_name, direction
    )

    fig.savefig(
        f"artifacts/eda/day_type/{params_hash[:7]}_{station_id}_sg_dist_matrix_plot_{direction}.jpg",
        dpi=200,
        bbox_inches="tight",
    )

    record_artifact(
        f"{station_id}_sg_dist_matrix_plot_{direction}", params_str, params_hash
    )

    _sg_dist_matrix_anomalies = compute_sg_dist_matrix_anomalies(bounds, D, dates)
    tables.sg_dist_matrix_anomalies(
        _sg_dist_matrix_anomalies, params_hash, params_str, station_id, direction
    )


# 1 plot per station (2 panels: ins/outs), 12 curves (1 per month)
def sm_profile_plot(station_df, params_str, params_hash):
    station_id, station_code, station_name = get_station_details(station_df)

    # time_cols will define the horizontal axis
    time_cols = time_min_cols(station_df.columns)

    # extract time series per station
    ti_series_df, to_series_df = station_time_series(station_df)

    # compute data to plot: envelopes
    # check-ins
    ti_curves = {}
    ti_m_groups = ti_series_df.groupby("month")
    for month, ti_m_group in ti_m_groups:
        ti_m_group_matrix = ti_m_group.drop(columns=TIME_SERIES_PREFIX_COLS).values
        med = median(ti_m_group_matrix, axis=0)
        q25, q75 = percentile(ti_m_group_matrix, [25, 75], axis=0)
        n = ti_m_group_matrix.shape[0]
        ti_curves[month] = (med, q25, q75, n)

    # check-outs
    to_curves = {}
    to_m_groups = to_series_df.groupby("month")
    for month, to_m_group in to_m_groups:
        to_m_group_matrix = to_m_group.drop(columns=TIME_SERIES_PREFIX_COLS).values
        med = median(to_m_group_matrix, axis=0)
        q25, q75 = percentile(to_m_group_matrix, [25, 75], axis=0)
        n = to_m_group_matrix.shape[0]
        to_curves[month] = (med, q25, q75, n)

    # generate plot
    fig = _make_sm_profile_plot(
        time_cols, ti_curves, to_curves, station_id, station_code, station_name
    )

    # persist artifact
    fig.savefig(
        f"artifacts/eda/day_type/{params_hash[:7]}_{station_id}_sm_profile_plot.jpg",
        dpi=200,
        bbox_inches="tight",
    )
    record_artifact(f"{station_id}_sm_profile_plot", params_str, params_hash)


# 1 plot per station (2 panels: ins/outs), 5 curves (1 per weekday)
def swd_profile_plot(station_df, params_str, params_hash):

    wd_station_df = station_df[station_df["day_type"] == "WD"]

    station_id, station_code, station_name = get_station_details(wd_station_df)

    # time_cols will define the horizontal axis
    time_cols = time_min_cols(wd_station_df.columns)

    # extract time series per station
    ti_series_df, to_series_df = station_time_series(wd_station_df)

    # compute data to plot: envelopes
    # check-ins
    ti_curves = {}
    ti_wd_groups = ti_series_df.groupby("day_of_week")
    for wd, ti_wd_group in ti_wd_groups:
        ti_wd_group_matrix = ti_wd_group.drop(columns=TIME_SERIES_PREFIX_COLS).values
        med = median(ti_wd_group_matrix, axis=0)
        q25, q75 = percentile(ti_wd_group_matrix, [25, 75], axis=0)
        n = ti_wd_group_matrix.shape[0]
        ti_curves[wd] = (med, q25, q75, n)

    # check-outs
    to_curves = {}
    to_wd_groups = to_series_df.groupby("day_of_week")
    for wd, to_wd_group in to_wd_groups:
        to_wd_group_matrix = to_wd_group.drop(columns=TIME_SERIES_PREFIX_COLS).values
        med = median(to_wd_group_matrix, axis=0)
        q25, q75 = percentile(to_wd_group_matrix, [25, 75], axis=0)
        n = to_wd_group_matrix.shape[0]
        to_curves[wd] = (med, q25, q75, n)

    # generate plot
    fig = _make_swd_profile_plot(
        time_cols, ti_curves, to_curves, station_id, station_code, station_name
    )

    # persist artifact
    fig.savefig(
        f"artifacts/eda/day_type/{params_hash[:7]}_{station_id}_swd_profile_plot.jpg",
        dpi=200,
        bbox_inches="tight",
    )
    record_artifact(f"{station_id}_swd_profile_plot", params_str, params_hash)


def sg_dendrogram_plot(Z, labels, params_str, params_hash, day_type):
    fig, ax = plt.subplots(figsize=(8, 6), layout="constrained")
    dendrogram(Z, labels=labels, orientation="right", ax=ax)

    ax.set_xlabel("Ward linkage distance")
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.suptitle(
        "Station clustering: weekday profile shape", fontsize=13, fontweight="bold"
    )
    path = f"artifacts/eda/day_type/{params_hash[:7]}_sg_{day_type}_dendogram_plot.jpg"
    fig.savefig(path, dpi=200, bbox_inches="tight")

    record_artifact(f"sg_{day_type}_dendogram_plot", params_str, params_hash)


# rows: one per cluster, columns: check-ins / check-outs
# each panel overlays the normalized profile of every member station (thin)
# and the cluster median profile (bold)
def _make_sg_clusters_overlay_plot(X, names, labels, ti_cols, day_type):
    # each row of X is [ti_profile | to_profile], both in ti_cols order
    n_t = X.shape[1] // 2
    time_cols = [int(c.replace("ti_", "")) for c in ti_cols]
    x = list(map(time_int_to_minutes, time_cols))
    clusters = sorted(set(labels))

    fig, axes = plt.subplots(
        len(clusters),
        2,
        figsize=(14, 3.5 * len(clusters)),
        sharex=True,
        sharey="col",
        layout="constrained",
    )
    axes = axes.reshape(len(clusters), 2)  # keep 2D indexing with a single cluster

    halves = ((slice(0, n_t), "Check-ins"), (slice(n_t, None), "Check-outs"))

    for row, c in enumerate(clusters):
        members = [i for i, label in enumerate(labels) if label == c]
        for col, (half, title) in enumerate(halves):
            ax = axes[row, col]
            block = X[members, half]
            for i, profile in zip(members, block):
                ax.plot(x, profile, lw=1, alpha=0.7, label=names[i])
            ax.plot(x, median(block, axis=0), color="black", lw=2.5, label="median")
            ax.set_title(
                f"Cluster {c} - {title} (n={len(members)})", fontsize=11, loc="left"
            )
            ax.grid(True, alpha=0.3)
            ax.spines[["top", "right"]].set_visible(False)

        axes[row, 0].set_ylabel("share of daily total")
        axes[row, 1].legend(
            frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1)
        )

    ax_range = range(time_cols[0] - time_cols[0] % 100, time_cols[-1] + 1, 100)
    for ax in axes[-1]:
        ax.set_xticks(list(map(time_int_to_minutes, ax_range)))
        ax.set_xticklabels(list(map(time_int_to_str, ax_range)))
        ax.set_xlabel("time of day")
        ax.tick_params(axis="x", rotation=45)

    fig.suptitle(
        f"Station clusters: normalized {day_type} profiles",
        fontsize=14,
        fontweight="bold",
    )

    return fig


def sg_clusters_overlay_plot(
    X, names, labels, ti_cols, params_str, params_hash, day_type
):
    fig = _make_sg_clusters_overlay_plot(X, names, labels, ti_cols, day_type)
    fig.savefig(
        f"artifacts/eda/day_type/{params_hash[:7]}_sg_{day_type}_clusters_overlay_plot.jpg",
        dpi=200,
        bbox_inches="tight",
    )
    plt.close(fig)
    record_artifact(f"sg_{day_type}_clusters_overlay_plot", params_str, params_hash)
