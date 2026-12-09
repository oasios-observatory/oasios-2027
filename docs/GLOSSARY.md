# OASIOS Glossary

- **independent ASI system** *(draft, for human approval)*: a system with its own goals that is controlled by a distinct actor. Instances or components of one system, and a collective that acts as one agent, count as one system.

- **retrospective**: observations backfilled from historical archives using publication or event dates (`backfilled = 1`), reflecting historical availability rather than real-time awareness.
- **real_time**: observations collected and time-stamped as they occurred (`backfilled = 0`).
- **series_definition**: an immutable, versioned specification of a time series (source, query, frequency, transformation, time basis, mode).
- **analysis_plan**: a pre-registered question, series, recipe, parameters, cut-off date, and no-effect criterion hashed before execution.
- **doubling_time**: estimated periods required for a quantity to double under a constant log-linear growth rate (`ln(2) / slope`), conditional on the model structure.
- **rolling_origin**: sequential out-of-sample evaluation moving the forecast origin forward without future leakage.
