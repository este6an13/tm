# 🚊 Stochastic Modelling for Bogotá's BRT System

Sibling repo to [OSLTM](https://github.com/este6an13/osltm). OSLTM is a sandbox where ideas were generated and tried without much order. TM is where results are built deliberately, one question at a time, with the aim of producing reproducible, statistically justified findings that could be published.

### Currently I have:

#### Data Pipeline: Downloads and Stores the Data

The data pipeline is design so that user can download a representative subset of the data. Check-ins and check-outs data in TM Open Data website is huge, so it makes sense to work with a subset, specially in these first development and exploratory phases.

- `sampling/dates.py`: A script to run a stratified sampling on dates. A startum is a `(year, month, day_type)` combination, and the purpose of it is to get a handful of dates to work on in the pipeline downstream, since it would be too heavy to use all the available dates, and also, it needs to be stratified to guarantee I have a minimal number of samples per combination.

- `download.py`: A script to download check-ins and check-outs data from TM open data portal. The idea is to only download files for the sampled dates. It removes unused columns at the end, which saves disk space.

- `sampling/stations.py`: A script to read the available stations in the available sampled dates files. Once loaded, we parse them to get a unified structure `(code, name)`, and finally perform the sampling.

- DB setup: I've been adding the main models and their repo layers, which now allows me to start persisting and reading data. I use SQLite engine and SQLAlchemy as ORM.

- `populate.py`: This is the step that persist the pipeline data to the database. I store stations, and counts in this step. Counts are computed in aggregate based on the specified window in minutes.
I also keep track of processed files, just to not re-compute on every run unless the users wants so.
In earlier steps of the pipeline we store the sampling runs params and results for reproducibility

> Why sampling stations? This is to speed-up the pipeline in the experimentation stages. We may not want to run experiments on the +100 stations in the beginning, and also, if we use a subset of stations, the database will have less data liberating disk space. At some point we may want to analyze all stations, since we may be interested in classifying them based on their profiles, but that will be a future step, if I decide going that route.

#### Exploratory Data Analysis:

Each analysis answers one question. They all work on the same unit: the daily profile of a station, i.e. its check-ins and check-outs per 15-minute window between 04:00 and 23:00.

> **Data completeness.** A (date, station) is used only if at least 90% of its 15-minute windows between 06:00 and 19:45 have data. The source has no row for a window with zero trips, so empty windows early in the morning or late at night are treated as zero trips, not as missing data; only gaps during core hours point to an outage. An earlier rule checked the whole 04:00–23:00 range, which dropped quiet days (e.g. every Sunday at Escuela Militar) and biased the samples toward busy days.

#### 1. Day types: are weekdays, Saturdays and Sundays/holidays different? (`src/eda/day_type.py`)

My first hypothesis is that check-ins and check-outs time series can be grouped in 3 groups for all stations: weekdays, saturdays and sundays/holidays. I want to show, for almost all stations, time series are similar every weekday, every saturday and every sunday/holiday, but behave differently across groups. Everyone that has used TM in these days in Bogotá, knows that this seems to be true for the majority of the stations. The analysis should also show that a Tuesday shouldn't be too different from a Friday, so that's why I go with a full weekday group instead of splitting by day of week.

The statistic is R = mean between-group distance / mean within-group distance (Euclidean, on raw counts), per station, direction and day type, with a 95% bootstrap CI (5000 resamples of days).

**Finding:** the hypothesis holds at all 13 sampled stations. Every R has its CI above 1 (p = 1.0 in every row):

| Median R (IQR) | WD | SA | SH |
|---|---|---|---|
| Check-ins | 2.92 (2.76–3.16) | 4.86 (3.89–5.20) | 7.86 (5.73–8.50) |
| Check-outs | 2.16 (2.05–2.49) | 3.52 (2.75–3.98) | 5.40 (3.93–6.94) |

- Weekdays have the lowest R because they vary more among themselves; Sundays/holidays are the most internally consistent.
- The weakest case is Escuela Militar's Saturday check-ins: R = 1.10 (CI 1.01–1.30), above 1 but only just.
- Two days behave like holidays without being formal ones: *Sábado Santo* and *December 24th*. I keep them in their calendar day type and report them; they widen the within-group distances, so R is a conservative estimate.

#### 2. Seasonality: do weekday profiles change across months? (`src/eda/seasonality.py`)

Same R statistic, but grouping weekdays by month, and with correlation distance so only the *shape* of the profile counts. Only 4 stations (Virrey, San Mateo, Portal Sur, General Santander) have enough weekdays per month (~12) for this test.

**Finding:** the shape of the weekday profile is stable across the year; what changes is volume.
- December is the lowest month at all 4 stations in both directions (R = 0.22–0.69): its weekdays are less alike than weekdays from different months, because December mixes normal working weeks with the pre-Christmas and holiday weeks. January is also low-volume.
- No other month separates consistently across stations, and the monthly profile plots show the twelve curves sharing one silhouette and differing mainly in peak height.
- Grouping by calendar quarter hides the December effect (Q4 mixes October and November with December), so month is the right resolution.
- With a single year of data, a month effect can't be told apart from a one-off event that year.

#### 3. Station archetypes: can stations be grouped by profile shape? (`src/eda/clusters.py`)

Each station is summarized by its normalized median weekday profile (check-ins and check-outs concatenated, each summing to 1, so volume is left out) and clustered with Ward linkage.

**Finding:** three archetypes, confirmed visually by overlaying each cluster's profiles:

| Archetype | Stations | Weekday shape |
|---|---|---|
| Destination | Virrey, Escuela Militar, Museo Nacional, El Tiempo, Calle 57, Suba–Calle 100 | sharp 08:00 check-out peak and 17:00 check-in peak: people arrive to work and leave |
| Mixed | Portal El Dorado, Mazurén, Santa Isabel | morning and evening peaks in both directions |
| Origin | San Mateo, Portal Sur, Portal Tunal, General Santander | 06:00 check-in peak and 18:30 check-out peak: residential |

General Santander sits between origin and mixed (small secondary peaks), and Calle 57 has flatter peaks than the rest of the destination group.

### Artifacts Reference

Artifacts are just data and plots the scripts generate that could be reported. I use a naming convention for them to maintains everything organzied.

- `sg_r_ci_table_`: Table, each row a station, day type (g) combination. Includes the R score calculated as between/within group distances. If greater than 1, it means groups are different as hypothesized. I include a confidence interval calculated after a bootstrap procedure.

- `g_mr_ci_p_table_`: Table, each row a day type (g). Using the data from the previous artifact, it aggregates all stations and reports one row per day type. I report median R score, percentiles and the proportion of stations whose score is greater than 1.

- `sg_profile_plot`: Time series with envelops (Median + IQR). Two panels, one per direction. In each panel one time series per day type. This is to visualize if the time series fo different day types look similar.

- `sg_r_ci_plot`: Caterpillar/Forest plot; it has one panel per (direction, day_type) combination. Each panel plots the CI per station. If the lower end is higher than `1.0`, it suggests there are detectable differences between day types for that particular station.

- `sg_dists_clouds_plot`: Raincloud plot per station and direction. Two panels in each plot: the first has the between distances of each day type pair (WD vs SA, SA vs SH, WD vs SH) and the second has the within distances of each day type (WD, SA, SH). If the clouds in the first panel are more to the right than those in the second panel, it suggest there are differences between types for that particular station and direction. This plot is useful because it reallw helps visualizing the pairs comparison, and shows overlaps.

- `sg_dist_matrix_plot`: This is a matrix rendered as a heatmap. Darker tones mean higher distances. Each cell in the matrix is one specific date. We have some "macro-cells", one per day type. THe diagonal should be lighter. It shows within distances. The between distances of each pairs are both in the upper and lower triangles and if all is consistent they should show darker. This plot is useful because it helps identify any potential anomaly. For instance ia specific row/column is darker than the other cells in a macro-cell, it means that day behaved differently. I found for instance that *Sábado Santo* and *December 24th* show those behaviors, because they aren't formally holidays but they dynamics are similar to one.

- `sg_dist_matrix_anomalies`: Table per station and direction, ranking days by their mean distance to the other days of the same day type (and the ratio to the day type's median). It's the numeric companion of the heatmap, used to name the anomalous days.

- `sm_profile_plot`: Weekday profiles per month (median per month), one panel per direction. Used for seasonality: it shows that the shape of the weekday profile is stable across the year and that months differ mainly in volume, with December and January clearly lower.

- `swd_profile_plot`: Profiles per day of the week (Monday to Friday), to check that individual weekdays behave alike and justify pooling them into a single weekday group.

- `sg_dendrogram_plot`: Hierarchical clustering (Ward) of stations by the shape of their normalized median profile (check-ins and check-outs concatenated, each summing to 1), one per day type.

- `sg_clusters_table`: Table mapping each station to its cluster for a given day type, from cutting the dendrogram.

- `sg_clusters_overlay_plot`: One row per cluster, check-ins and check-outs side by side. Each panel overlays the normalized profile of every member station and the cluster median, to check that the stations grouped together really share the same daily shape.

- `sm_r_ci_table_`: Table, each row a station, day type and month combination, with the seasonality R score (between/within month distances) and its bootstrap confidence interval.

### What's next:

- Publish the preliminary EDA results as HTML pages.
- Cluster stations on Saturday and Sunday/holiday profiles too, to see whether they keep their archetype on weekends.
- Then the modelling phase, structured by what the EDA found: profile shape by day type × station archetype, and volume handled separately (with December and January lower).

### Backlog:

- Make data pipeline stations sampling independent of the dates sampling: I should use a method that doesn't have to look at the files to get the stations, maybe using the TM API.
- Some stratified sampling may be useful later once we characterize the stations profiles a bit
- Because stations depend on dates sampling, some dates don't have certain station, and it may break downstream analysis using a different sampling. Not sure how to fix this at this moment, since I wouldn't like analysis scripts to trigger a data pipelien to collect that data.

### How this codebase is written

The first version of this repo (data pipeline, day-type and seasonality analyses) was written by hand, as practice and because it was meant to become an MSc thesis. That's no longer the plan, and the priority now is to deliver results sooner and explore more of the data than manual EDA allows, so development is now AI-assisted (Claude Code).

What hasn't changed is the standard: every analysis starts from an explicit question, every change is reviewed before it's committed, every artifact can be traced to the parameters that produced it, and I study and understand every statistical method before relying on its results. Authorship of the lines matters less than whether the results are verified.
