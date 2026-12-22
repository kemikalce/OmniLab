# Experiment 001: SQLite Index Performance

## Objective
Measure the effect of a SQLite B-tree index on point-lookup performance.

## Environment
- SQLite: 3.55.0
- Python: 3.14.10
- Platform: Android 13 / Termux / aarch64
- Database: In-memory SQLite

## Methodology
- Dataset sizes: 100, 1,000, 10,000, 100,000 records.
- Lookups: 200 per measurement.
- Repetitions: 3, using median elapsed time.
- Same deterministic dataset and lookup keys for both conditions.
- Execution order reversed in a second run.

## Results
Two-run average:

| Records | Plain lookup | Indexed lookup | Approx. speedup |
|---:|---:|---:|---:|
| 100 | 7.67 ms | 4.80 ms | 1.6x |
| 1,000 | 38.55 ms | 5.20 ms | 7.4x |
| 10,000 | 355.72 ms | 5.70 ms | 62.4x |
| 100,000 | 4.83 s | 7.59 ms | 636x |

## Query-plan validation
Without index:
SCAN t

With index:
SEARCH t USING INDEX i (key=?)

Validation confirms SQLite used a table scan without the index and an index search with it.

## Source identity
File: ai/agent/core/index_benchmark.py

SHA-256:
7ec687645f20c5e474b3e12316cbc9741119f3906ebf15a5cb58c86c6d1bc6a7

## Finding
Indexed point-lookups showed a substantial performance advantage as dataset size increased in this in-memory benchmark.

## Limitations
- Only three timing repetitions per condition.
- No warm-up phase.
- Index construction cost excluded.
- Memory and storage overhead not measured.
- In-memory results may differ from persistent database performance.
- Results are specific to the tested environment.

## Classification
Provisional finding. Further testing on a persistent database is required before generalizing to OmniLab production workloads.
