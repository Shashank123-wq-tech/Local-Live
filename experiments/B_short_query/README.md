# Experiment B: Short Category-Search Query

## Objective

Test whether removing appended benchmark instructions from the category
embedding query improves service-category retrieval.

## Approach

The B_short_query variant uses the query text before the appended
"Location:" section for category search. This experiment does not
fine-tune model weights.

## Evaluation

- Benchmark: LocaleLive_Grounded25_v1
- Queries: 25 development queries
- Execution mode: controlled_iot
- Workflow model: openai/gpt-oss-20b
- Judge model: gpt-4.1-mini
- DeepEval version: 4.3.5
- Source run: lab_B_short_query_20261130_071532

## Results

| Metric | Mean | Valid scores |
|---|---:|---:|
| Category Hit@1 | 0.7500 | 24/25 |
| Category Hit@3 | 0.9167 | 24/25 |
| Category MRR@3 | 0.8194 | 24/25 |
| Candidate recall | 0.1796 | 24/25 |
| Final Precision@3 | 0.5000 | 24/25 |
| Final Recall@3 | 0.1796 | 24/25 |
| Answer relevancy | 0.7737 | 21/25 |
| Contextual precision | 0.5000 | 20/25 |
| Contextual recall | 0.2433 | 20/25 |
| Faithfulness | 0.9156 | 18/25 |

Workflow status: 21 successful, 3 empty answers, 1 error.

## Interpretation

Focused query text improved category retrieval in the observed development
results. Generation failures and unsupported claims remained. Judge means
exclude unavailable scores; they are not whole-benchmark success rates.

## Limitations

References were marked unreviewed at evaluation time. Results are
provisional and apply to the controlled internal RAG path, not autonomous
external-search routing or the complete deployed application.

## Files

- implementation/: preserved B backend, runtime and experiment manifest.
- evaluation_tools/: supporting experiment and scoring scripts.
- results/: original scores, scoring configuration and run manifest.

The original dataset and complete workflow traces remain in the local
evaluation archive. Dataset paths recorded in manifests may require
mounting or adjustment when reproducing the experiment.
