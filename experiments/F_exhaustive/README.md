# F-exhaustive: Collection-Coverage Diagnostic

## Objective

Measure whether searching all frozen-snapshot collections recovers relevant
documents missed by top-three category retrieval.

## Approach

Search all snapshot collections per service group, then apply the existing
geographic and service constraints, deduplication, ranking and result limits.
Generation receives selected evidence rather than the complete dataset.

This removes category-selection coverage as a retrieval restriction.
It does not demonstrate improved Milvus ranking or model-weight fine-tuning.

## Evaluation setup

- Benchmark: LocaleLive_Grounded25_v1
- Queries: 25 development queries
- Mode: controlled_iot
- Dataset: 31,619 retained records across 500 collections
- Source run: lab_F_exhaustive_20261202_083313
- Scoring: deterministic retrieval metrics
- Reference status: provisional; independent approval not established

## Original exhaustive results

| Metric | Mean | Scored queries |
|---|---:|---:|
| Candidate recall | 0.999130 | 25 |
| Final Precision@3 | 0.946667 | 25 |
| Final Recall@3 | 0.303789 | 25 |

Workflow completion: 24 successful, 1 error.

G24 failed during generation because the request exceeded the Groq account
token limit. Its retrieval had completed, so retrieval scores were available.

Category Hit@1 was 0.96, Hit@3 was 1.00 and MRR@3 was 0.98.
These rankings did not restrict exhaustive collection selection.

No DeepEval judge results are reported for this run.

## Compact-metadata correction

The original generator prompt included the full collection lists and
eligible document IDs from the retrieval audit.

The compact_metadata_fix implementation replaces that prompt metadata
with summary counts and selected IDs. The full audit remains in traces.

A separate G24 test completed successfully with identical ordered selected
document IDs. This demonstrates recovery from the oversized request for
that test, not a measured overall answer-quality improvement.

The compact variant's full evaluation is incomplete. Across the reported
full-run and retry attempts, G01-G20 completed; G21-G25 remained unresolved
after provider quota failures. Original-run metrics above must not be
attributed to that compact variant.

## Interpretation and limitations

Exhaustive retrieval substantially improved candidate coverage relative
to the reported F-top3 result. Final Precision@3 uses a fixed denominator:
unfilled slots can lower the score even when fewer than three places qualify.

Recall@3 measures coverage of all qualifying reference documents, so its
maximum depends on the size of each query's relevant set.

Results apply to a controlled internal RAG branch with explicit benchmark
constraints. They do not certify live search, autonomous external routing,
current business facts or performance on unseen queries.

## Reproduction

See evaluation_tools/README.md for environment preparation, runner and
scoring commands. Use implementation/ for the original exhaustive branch;
compact_metadata_fix/ contains the separately documented prompt correction.

Matching snapshot and benchmark files are required separately.
Preserve manifests and hashes when reproducing results.

## Contents

- implementation/: preserved original exhaustive code.
- compact_metadata_fix/: separate prompt-metadata correction.
- evaluation_tools/: experiment and scoring scripts.
- results/: original deterministic reports and run manifest.

Complete original workflow traces remain in the local evaluation archive.
