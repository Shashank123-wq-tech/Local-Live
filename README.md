## RAG Experiments and Evaluation

The internal RAG pipeline was evaluated on a 25-query development benchmark
using a frozen Toronto dataset snapshot. The snapshot contains 31,619 retained
documents across 500 collections; 5,413 pending records and one excluded record
remain outside the evaluation corpus.

Experiments used the `controlled_iot` mode to evaluate category retrieval,
place retrieval, evidence selection, generation, and response review.
These results do not evaluate autonomous routing to Google Maps or web
search, or the complete deployed application.

### Experimental Configurations

| Experiment | Change |
|---|---|
| A — Existing pipeline | Preserved the original internal retrieval and generation behavior |
| B — Short search query | Removed appended benchmark instructions from the category-search query |
| F — Top 1 category | Applied geographic and service constraints, deduplication, and ranking before selecting results from one category |
| F — Top 3 categories | Applied the same selection process across the three highest-ranked categories |
| Generation-budget replay | Compared 2,048-token and 4,096-token budgets using preserved generation inputs |
| Reviewer replay | Tested evidence-aware revision using a preserved answer and its retrieved context |

The F configurations combine several retrieval and evidence-selection
changes. Their improvement over A cannot be attributed to a single change.
The F-top1 versus F-top3 comparison specifically examines expanding category
coverage while retaining the same selection policy.

### Evaluation Metrics

Deterministic retrieval measurements include:

- **Category Hit@1 and Hit@3:** whether an acceptable category appears within
  the first one or three category results.
- **Category MRR@3:** mean reciprocal rank of the first acceptable category
  within the first three results.
- **Candidate recall:** coverage of qualifying reference documents across
  the retrieved candidate pool.
- **Final Precision@3:** qualifying documents in the final three evidence
  slots, using a fixed denominator of three.
- **Final Recall@3:** coverage of all qualifying reference documents within
  the final three evidence slots.

Generation and context quality were evaluated using DeepEval:

- **Contextual precision:** relevance and ordering of retrieved evidence.
- **Contextual recall:** support for reference-answer claims.
- **Answer relevancy:** relevance of the response to the request.
- **Faithfulness:** support for answer claims in the supplied context.

The reported lab evaluations used **DeepEval 4.3.5** with
**gpt-4.1-mini** as the judge. Workflow traces recorded
**openai/gpt-oss-20b** as the generation model.

### Development Results

| Metric | A: Existing pipeline | B: Short search query | F: Top 1 category | F: Top 3 categories |
|---|---:|---:|---:|---:|
| Category Hit@1 | 0.520 | 0.750 | 0.960 | 0.960 |
| Category Hit@3 | 0.920 | 0.917 | 1.000 | 1.000 |
| Category MRR@3 | 0.720 | 0.819 | 0.980 | 0.980 |
| Candidate recall | 0.078 | 0.180 | 0.803 | 0.906 |
| Final Precision@3 | 0.306 | 0.500 | 0.853 | 0.920 |
| Final Recall@3 | 0.071 | 0.180 | 0.269 | 0.280 |
| Contextual precision | 0.262 | 0.500 | 0.958 | 0.958 |
| Contextual recall | 0.132 | 0.243 | 0.791 | 0.862 |
| Answer relevancy | 0.719 | 0.774 | 0.970 | 1.000 |
| Faithfulness | 0.984 | 0.916 | 0.982 | 0.983 |

Values are rounded. A and B use their lab-scored aggregate reports.
F-top1 and F-top3 use paired comparison means. Valid-score counts differ
across metrics and experiments, so this table is descriptive rather than
a fully paired four-way comparison.

For the F comparison, deterministic metrics cover 25 paired queries.
Contextual precision and recall cover 24 pairs; answer relevancy and
faithfulness cover 23 pairs. Missing judge scores are excluded rather
than treated as zero.

### Interpretation

**F_constraints_top3 is the best observed development configuration for
retrieval coverage among the reported experiments.**

Compared with F-top1, it increased:

- Candidate recall from **80.3% to 90.6%**.
- Final Precision@3 from **85.3% to 92.0%**.
- Contextual recall from **79.1% to 86.2%**.

Category ranking remained unchanged between these two configurations.
The improvement came from searching additional categories and recovering
qualifying records that were unavailable through the first category alone.

The paired candidate-recall improvement was **10.30 percentage points**,
with a query-bootstrap 95% interval of **0.67 to 22.30 percentage points**.
The contextual-recall improvement was **7.08 percentage points**, with an
interval of **−0.42 to 16.04 percentage points**; this interval includes zero.

Final Recall@3 uses every qualifying document as its denominator. It can
therefore remain low even when the requested three results are correct.
For example, retrieving three qualifying documents from a set of 24 gives
a recall of 0.125.

High faithfulness does not prove task correctness: an answer can remain
consistent with irrelevant or incomplete retrieved evidence. Likewise,
answer relevancy of 1.000 does not establish factual accuracy or complete
workflow success.

The token-budget replay did not establish that a larger budget consistently
improved answer correctness. The reviewer replay demonstrated rejection
of irrelevant recommendations, but could not recover missing evidence.

### Limitations and Review Status

These results are **provisional development results**:

- All 25 reference records were marked unreviewed in the supplied reports.
  Independent reference review remains necessary.
- These queries informed development and are not an untouched test set.
- The F configurations use explicit benchmark query structure and constraints;
  generalization to unrestricted natural-language requests remains untested.
- Snapshot evidence does not establish current business status, live opening
  hours, or real-time occupancy.
- Workflow failures, empty answers, and missing judge scores must be reported
  separately from valid-score averages.
- Completion rate, latency, token usage, and performance on independently
  reviewed held-out queries are required before selecting a production
  configuration.

### Experiment Artifacts

Local experiment artifacts are stored under:

| Directory | Contents |
|---|---|
| `evaluation_work/runs/` | Per-query workflow traces and associated lab score directories |
| `evaluation_work/scores/` | Earlier evaluation score reports |
| `evaluation_work/replays/` | Generation-budget and reviewer replay outputs |
| `evaluation_work/lab/` | Prepared code for individual experiment configurations |
| `LocaleLive_Grounded25_v1/` | Versioned query specifications and proposed reference records |
| `datasets/LocaleLive_candidate_v1/` | Frozen dataset snapshot |

Inside the evaluation container, `evaluation_work/` is mounted as `/work`.

Preserve original traces, failed runs, scoring configurations, benchmark
versions, and snapshot hashes. Independently reviewed references should be
released as a new benchmark version without overwriting the original
experimental evidence.
