from datetime import date
from itertools import combinations

from numpy import concatenate, quantile
from numpy.random import default_rng
from scipy.spatial.distance import cdist, pdist

from src.data.load import get_complete_dates, load_counts
from src.eda.artifacts import plots, tables
from src.eda.utils import (
    frame_time_columns,
    get_station_details,
    station_time_series,
)
from src.utils.day_types import DAY_TYPES
from src.utils.hash import hash_params
from src.utils.seeds import SEED_BOOTSTRAP_SG_TIME_SERIES

BOOTSTRAP_ITER = 5000

# shape-only distance: volume differences between months are left out
DISTANCE_METRIC = "correlation"

rng = default_rng(SEED_BOOTSTRAP_SG_TIME_SERIES)

MONTHS = range(1, 13)
MONTHS_PAIRS = list(combinations(MONTHS, 2))


# sample N rows with replacement
def sample_with_replacement(arr):
    N = len(arr)
    idx = rng.choice(range(N), N)
    return arr[idx]


def station_months_matrices(day_type_df, bootstrap=False):
    sm_matrices = {}
    for month, month_df in day_type_df.groupby("month"):
        matrix = month_df[frame_time_columns(month_df)].values
        sm_matrices[month] = sample_with_replacement(matrix) if bootstrap else matrix
    return sm_matrices


def within_months_analysis(sm_matrices):
    dist_arrays = {}
    means = {}
    for m in MONTHS:
        dist_array = pdist(sm_matrices[m], metric=DISTANCE_METRIC)
        mean = dist_array.mean()  # already excludes diagonal
        means[m] = mean
        dist_arrays[m] = dist_array
    return means, dist_arrays


def between_months_analysis(sm_matrices):
    dist_arrays = {}
    for m1, m2 in MONTHS_PAIRS:
        pair_dist_matrix = cdist(
            sm_matrices[m1], sm_matrices[m2], metric=DISTANCE_METRIC
        )
        pair_dist_array = pair_dist_matrix.ravel()  # 1D to concatenate
        dist_arrays[(m1, m2)] = pair_dist_array

    dist_matrix = concatenate(list(dist_arrays.values()))
    return dist_matrix.mean(), dist_arrays


def _analyze_time_series(t_series_df, bootstrap=False):
    sm_matrices = station_months_matrices(t_series_df, bootstrap)
    w_means, w_dists = within_months_analysis(sm_matrices)
    b_mean, b_dists = between_months_analysis(sm_matrices)
    res = []
    for month, w_mean in w_means.items():
        R = b_mean / w_mean
        res.append((month, R))
    return res, w_dists, b_dists


def repeat_time_series_analysis(t_series_df):
    results = {}
    intervals = {}
    for _ in range(BOOTSTRAP_ITER):
        # perform 1 bootstrap iteration
        partial_result, _, _ = _analyze_time_series(t_series_df, bootstrap=True)
        # aggregate results
        for month, R in partial_result:
            results.setdefault(month, []).append(R)

    # compute CI per day_type
    for month, arr in results.items():
        q025, q975 = quantile(arr, [0.025, 0.975])
        intervals[month] = (q025, q975)

    return intervals


def analyze_time_series(t_series_df, bootstrap=False, day_types=DAY_TYPES):
    RESULTS = {}
    for day_type, day_type_df in t_series_df.groupby("day_type"):
        if day_type not in day_types:
            continue
        obs, _, _ = _analyze_time_series(day_type_df)
        if bootstrap:
            intervals = repeat_time_series_analysis(day_type_df)

        # organize results
        results = {}
        for month, R in obs:
            key = (day_type, month)
            results[key] = (R, intervals[month])
            print(
                day_type,
                month,
                round(R, 5),
                f"({round(intervals[month][0], 5)}, {round(intervals[month][1], 5)})",
            )
        RESULTS[day_type] = results
        print()
    print()
    return RESULTS


def generate_station_artifacts(station_df, params_str, params_hash):
    # station day type profiles (envelopes)
    plots.sm_profile_plot(station_df, params_str, params_hash)
    plots.swd_profile_plot(station_df, params_str, params_hash)


def analyze_station(
    station_df,
    params_str,
    params_hash,
    bootstrap=False,
    day_types=DAY_TYPES,
    artifacts=False,
):
    ti_series_df, to_series_df = station_time_series(station_df)
    # dists shapes are nested: [{m1: w1, ...} {p1: b1, ...}]
    print("CHECK-INS")
    ins_results = analyze_time_series(ti_series_df, bootstrap, day_types=day_types)
    print("CHECK-OUTS")
    outs_results = analyze_time_series(to_series_df, bootstrap, day_types=day_types)

    if artifacts:
        generate_station_artifacts(station_df, params_str, params_hash)

    return ins_results, outs_results


def analysis():
    """
    1: Portal El Dorado
    6: Virrey
    8: Mazurén
    9: San Mateo
    10: Portal Sur
    11: Santa Isabel
    14: Escuela Militar
    18: Museo Nacional
    20: El Tiempo
    21: Portal El Tunal
    22: General Santander
    25: Calle 57
    29: Suba Calle 100
    """

    # analysis params
    TIME_MIN = 400
    TIME_MAX = 2300
    WINDOW_MINUTES = 15
    # STATION_IDS = [1, 6, 8, 9, 10, 11, 14, 18, 20, 21, 22, 25, 29]
    # only these stations were sampled deeply enough for a monthly test
    # (~12 weekdays per month); the rest only have the base stratified sample
    # (~3 days per month and day type), too few for within-month distances
    STATION_IDS = [6, 9, 10, 22]
    # PLOT_STATION_IDS = [1, 8, 9, 10, 11, 14, 18, 20, 21, 22, 25]
    # PLOT_STATION_IDS = [9]
    # SEED_BOOTSTRAP_SG_TIME_SERIES is another param

    START_DATE = date(2025, 1, 1)
    END_DATE = date(2025, 12, 31)

    STATION_DATES = get_complete_dates(
        START_DATE, END_DATE, STATION_IDS, TIME_MIN, TIME_MAX, WINDOW_MINUTES
    )

    DAY_TYPES_OVERRIDE = ["WD"]  # I'm only interested in analyzing seasonality in WD

    params_dict = {
        "time_min": TIME_MIN,
        "time_max": TIME_MAX,
        "window_minutes": WINDOW_MINUTES,
        "station_ids": STATION_IDS,
        "day_types": DAY_TYPES_OVERRIDE,
        "metric": DISTANCE_METRIC,
        "bootstrap_iter": BOOTSTRAP_ITER,
        "seed": SEED_BOOTSTRAP_SG_TIME_SERIES,
        "start_date": str(START_DATE),
        "end_date": str(END_DATE),
        "station_dates": sorted([f"{dt}:{s_id}" for dt, s_id in STATION_DATES]),
    }

    params_str, params_hash = hash_params(params_dict)
    print(params_hash[:7])

    # station_ids=,
    counts_df = load_counts(
        time_min=TIME_MIN,
        time_max=TIME_MAX,
        station_ids=STATION_IDS,
        station_dates=STATION_DATES,
        window_minutes=WINDOW_MINUTES,
    )
    print("counts:", len(counts_df))

    station_groups = counts_df.groupby("station_id")

    _sm_r_ci_table_ins = []
    _sm_r_ci_table_outs = []

    for _, station_df in station_groups:
        if len(station_df) < 200:
            continue

        station_id, station_code, station_name = get_station_details(station_df)

        print(station_name)
        INS_SM_RESULTS, OUTS_SM_RESULTS = analyze_station(
            station_df,
            params_str,
            params_hash,
            bootstrap=True,
            day_types=DAY_TYPES_OVERRIDE,
            artifacts=True,
        )

        # results are of the form {'WD': {('WD', month): (observed R, (lo, hi))}}
        for rows, sm_results in (
            (_sm_r_ci_table_ins, INS_SM_RESULTS),
            (_sm_r_ci_table_outs, OUTS_SM_RESULTS),
        ):
            for day_type_results in sm_results.values():
                for (day_type, month), (R_obs, (q_025, q_975)) in (
                    day_type_results.items()
                ):
                    rows.append(
                        (
                            station_id,
                            station_code,
                            station_name,
                            day_type,
                            month,
                            R_obs,
                            q_025,
                            q_975,
                        )
                    )

    # global artifacts
    tables.sm_r_ci_table(_sm_r_ci_table_ins, params_str, params_hash, "ins")
    tables.sm_r_ci_table(_sm_r_ci_table_outs, params_str, params_hash, "outs")


if __name__ == "__main__":
    analysis()
