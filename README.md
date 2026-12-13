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

My first hypothesis is that check-ins and check-outs time series can be grouped in 3 groups for all stations: weekdays, saturdays and sundays/holidays. That's tested in `src\eda\day_type.py` script. I want to show, for almost all stations, time series are similar every weekday, every sunday and every sunday/holiday, but behave differently across groups. I mean, the pattern of a weekday is different from the pattern of a saturday, and a sunday/holiday. Everyone that has used TM in these days in Bogotá, knows that this seems to be true for the majority of the stations. The analysis of this script should show that a Tuesday shouldn't be too different from a Friday, so that's why I go with a full weekday group instead of splitting by day of week.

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

### What's next:

- Day Type Groups: done. Weekdays, Saturdays and Sundays/holidays are clearly separated at every station analyzed.
- Seasonality: done for weekdays. The profile shape is stable across the year; what varies is volume, with December (and to a lesser extent January) clearly lower. With a single year of data, month effects and one-off events can't be told apart yet.
- Station Patterns: in progress. Clustering stations by profile shape suggests two archetypes: origin stations (morning check-ins, evening check-outs) and destination stations (the inverse).
- Rerun `day_type.py` and `seasonality.py` on all sampled stations after the per-station date-completeness fix.
- Publish the preliminary EDA results as HTML pages.

### Backlog:

- Make data pipeline stations sampling independent of the dates sampling: I should use a method that doesn't have to look at the files to get the stations, maybe using the TM API.
- Some stratified sampling may be useful later once we characterize the stations profiles a bit
- Because stations depend on dates sampling, some dates don't have certain station, and it may break downstream analysis using a different sampling. Not sure how to fix this at this moment, since I wouldn't like analysis scripts to trigger a data pipelien to collect that data.

### How this codebase is written

The first version of this repo (data pipeline, day-type and seasonality analyses) was written by hand, as practice and because it was meant to become an MSc thesis. That's no longer the plan, and the priority now is to deliver results sooner and explore more of the data than manual EDA allows, so development is now AI-assisted (Claude Code).

What hasn't changed is the standard: every analysis starts from an explicit question, every change is reviewed before it's committed, every artifact can be traced to the parameters that produced it, and I study and understand every statistical method before relying on its results. Authorship of the lines matters less than whether the results are verified.
