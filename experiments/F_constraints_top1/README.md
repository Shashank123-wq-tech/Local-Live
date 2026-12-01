# Experiment: F_constraints_top1

## Objective

Evaluate constraint-aware place retrieval using the top 1
category results per service group.

## Approach

Retrieve candidates from the selected categories, apply geographic and
service constraints, handle duplicates, and rank qualifying records
before selecting final evidence.

This experiment changes retrieval and evidence preparation; it does not
fine-tune model weights. The top-one versus top-three comparison examines
category coverage under the same selection policy.

## Evaluation

- Benchmark: LocaleLive_Grounded25_v1
- Queries: 25
- Execution mode: controlled_iot
- Judge model: gpt-4.1-mini
- DeepEval version: 4.3.5
- Source run: lab_F_constraints_top1_20261201_065832
- Workflow status counts: {"ok":25}

## Results

These values come from this run's summary.json. Paired comparison means
can differ because they include only queries scored in both experiments.

| Metric | Mean | Valid scores |
|---|---:|---:|
| candidate_recall | 0.8026 | 25/25 |
| final_precision_at_k | 0.8533 | 25/25 |
| final_recall_at_k | 0.2692 | 25/25 |
| hit_at_1 | 0.9600 | 25/25 |
| hit_at_3 | 1.0000 | 25/25 |
| initial_precision_at_k | 0.6667 | 25/25 |
| initial_recall_at_k | 0.2025 | 25/25 |
| mrr_at_3 | 0.9800 | 25/25 |
| answer_relevancy | 0.9702 | 23/25 |
| contextual_precision | 0.9583 | 24/25 |
| contextual_recall | 0.7910 | 24/25 |
| faithfulness | 0.9821 | 23/25 |

## Limitations

Results are provisional development measurements. Reference approval
must be checked against the included scoring report. These queries were
used during development and are not an untouched test set.

The controlled internal RAG evaluation does not certify autonomous
external-search routing or deployed-system behavior. Missing judge scores
are not treated as zero. High faithfulness does not establish that the
retrieved evidence is complete or factually correct.

## Files

- implementation/: preserved variant code and experiment manifest.
- evaluation_tools/: supporting experiment and scoring scripts.
- results/: original score files, scoring configuration and run manifest.

The original dataset and complete workflow traces remain in the local
evaluation archive. Reproduction requires the matching snapshot and
benchmark, with paths or mounts configured for the execution environment.
