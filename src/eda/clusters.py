from datetime import date

from numpy import vstack
from scipy.cluster.hierarchy import fcluster, linkage

from src.data.load import get_complete_dates, load_counts
from src.eda.artifacts import plots, tables
from src.eda.utils import (
    get_station_details,
    station_normalized_profile,
    time_series_columns,
)
from src.utils.hash import hash_params


def clustering(X):
    Z = linkage(X, method="ward")
    return Z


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
    STATION_IDS = [1, 6, 8, 9, 10, 11, 14, 18, 20, 21, 22, 25, 29]
    # STATION_IDS = [6, 9, 10, 22]
    # PLOT_STATION_IDS = [1, 8, 9, 10, 11, 14, 18, 20, 21, 22, 25]
    # PLOT_STATION_IDS = [9]

    START_DATE = date(2025, 1, 1)
    END_DATE = date(2025, 12, 31)

    STATION_DATES = get_complete_dates(
        START_DATE, END_DATE, STATION_IDS, TIME_MIN, TIME_MAX, WINDOW_MINUTES
    )

    DAY_TYPES = ["WD"]

    N_CLUSTERS = 3

    params_dict = {
        "time_min": TIME_MIN,
        "time_max": TIME_MAX,
        "window_minutes": WINDOW_MINUTES,
        "station_ids": STATION_IDS,
        "day_types": DAY_TYPES,
        "n_clusters": N_CLUSTERS,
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

    # same column order station_normalized_profile uses to build each row of X
    ti_cols, _ = time_series_columns(counts_df)

    for day_type in DAY_TYPES:
        ids, codes, names, vectors = [], [], [], []
        for _, station_df in station_groups:
            station_id, station_code, station_name = get_station_details(station_df)
            print(station_name)

            station_dt_df = station_df[station_df.day_type == day_type]

            station_dt_df = station_df[station_df.day_type == day_type]
            vector = station_normalized_profile(station_dt_df)
            ids.append(station_id)
            codes.append(station_code)
            names.append(station_name)
            vectors.append(vector)

        X = vstack(vectors)

        Z = clustering(X)
        plots.sg_dendrogram_plot(Z, names, params_str, params_hash, day_type)

        labels = fcluster(Z, t=N_CLUSTERS, criterion="maxclust")
        _sg_clusters_table = [
            (s_id, code, name, day_type, int(c))
            for s_id, code, name, c in zip(ids, codes, names, labels)
        ]

        tables.sg_clusters_table(_sg_clusters_table, params_str, params_hash, day_type)

        plots.sg_clusters_overlay_plot(
            X, names, labels, ti_cols, params_str, params_hash, day_type
        )


if __name__ == "__main__":
    analysis()
