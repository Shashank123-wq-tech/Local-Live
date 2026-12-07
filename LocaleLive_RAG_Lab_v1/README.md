# LocaleLive: layer-by-layer RAG experiments

Prepared for the source in `Local-Live (2)(5).zip`. No `.env` files were read.

This is a runnable experiment toolkit, not a claim that every experiment improves quality. It creates isolated source copies; the production repository and original Experiment A remain unchanged. Only established retrieval measures and four official DeepEval metrics are scored.

## 1. What this evaluates

Primary scope: fixed query/coordinates -> category retrieval -> local snapshot MongoDB -> context -> generation. Google Maps and Tavily stay blocked. `controlled_iot` overrides routing; it does not evaluate your deployed full agent, authentication, live geocoder or conversation persistence.

API embeddings and Groq inference still run. Original-branch variants also use ORS (cached on a matching request). Structured F variants compute straight-line distance and do not call ORS in their retrieval node. The existing runner still requests an ORS key during initialization; do not provide a fake key.

Your A results (52% Hit@1 versus 92% Hit@3) justify category experiments; they do not prove which change will work. Original A's two empty outputs were truncations; its ORS failure is separately classified.

## 2. Evidence and research safeguards

The uploaded references still have `reviewed=false`. Run diagnostic scores with `--allow-provisional`, but do not claim validated research results until you review them. Never batch-set review flags without review. Review category scope, all qualifying candidate IDs, ranking, hours, missing evidence and alternative valid answers. A SHA verifies identity, not truth.

`audit_references.py` checks source linkage and evidence field equality. It does NOT establish completeness of relevant IDs or validate every sentence. It never changes approvals.

The existing 25 queries have influenced implementation. They are development data. Freeze a separate independently reviewed held-out benchmark before final claims; avoid near-duplicate paraphrases of development cases. Repeat promising systems, not every bad configuration. Three repeats of 25 queries are still 25 query units.

No inference hook reads `expected_output`, `reference_evidence`, `reference_document_ids`, `preferred_document_ids` or per-query acceptable-collection mappings. The original harness still uses benchmark location, clock and coverage fixtures, and hash validation, as before. The structured variant parses *public query text*, including explicitly stated service types. This is a rule-based contract adapter for your existing benchmark, not a general-purpose natural-language parser. It fails on unsupported query syntax. Do not call its performance evidence of improved general query understanding.

## 3. Files and where changes belong

| Toolkit file | Production layer represented |
|---|---|
| `prepare_lab.py` | Copies source and inserts hooks into an isolated runner |
| `lab_hooks.py` search hook | `backend/src/vector_db/vector_database.py` and `agents/iot_engine.py` |
| `core.py` parsing | Future validated request schema in `state_graph.py` / `assistant_agent.py` |
| `core.py` eligibility/dedup/ranking | `mongo_db/database_connection.py`, `agents/iot_engine.py`, `serivce_recommender/sorting_serivces.py` |
| `lab_hooks.py` structured generator | `agents/generator_agent.py` and `agents_prompt.py` |
| `lab_hooks.py` budget/reviewer | `agents/generator_agent.py`, `agents/reviewer_agent.py` |
| `replay_generation.py` | Component experiment; no MongoDB/ORS/vector calls |
| `score_lab.py` | Standard deterministic and DeepEval scoring |
| `compare_runs.py` | Paired per-query comparison and bootstrap interval |

Do not copy all hooks into production blindly. Promote an improvement only after tests and held-out evaluation, using the corresponding production files above.

## 4. Defined configurations

Each configuration starts from the source you supply, NOT from the preceding experiment. Start with the uploaded/as-built backend, not files already modified for B/C/D. Keep an immutable copy of that source. The toolkit records hashes but cannot recover an old baseline if you have overwritten its code.

| Variant | Change | Compare against |
|---|---|---|
| A | Original branch plus trace instrumentation | Historical A as a replication, not byte-identical runner |
| B_short_query | Strip appended policy block only from category embedding input | A |
| C_whitespace | Replace concatenated newlines in descriptions with spaces | A |
| D_about | Preserve stored About in original generator context | A |
| E_hybrid | Short input plus lexical category token overlap + dense retrieval, fused by RRF(c=60) | B_short_query |
| F_constraints_top1 | New structured contract branch; first category per group; retrieve all candidates in radius, strict filters, dedup, explicit ranking, selected evidence, no ORS | New branch baseline, NOT a one-change A ablation |
| F_constraints_top3 | Same F branch, search three candidate categories per group | F_constraints_top1 |
| F_exhaustive | Same F branch, search all snapshot collections per group | F_constraints_top3; exhaustive diagnostic, not a vector-search improvement |
| G_budget | Original generator with explicit 4096 completion tokens | A; fixed-context replay is the cleaner comparison |
| H_reviewer | Add one evidence-aware reviewer revision after original generation | A; fixed-context replay recommended |
| COMBINED | F top3 + corrected whitespace + hybrid category search + generator 4096 + reviewer | Best individual configuration, then ablate components |

The hybrid lexical component is token-set Jaccard, NOT BM25. Dense retrieval uses ten category candidates for fusion. This is a defined configuration, not an optimized parameter choice. Search cost differs from A's top-three request; report this. Test E against B before claiming fusion helps.

F is a branch redesign. It parses radius/count/rating/hours/types from explicit query strings, respects the benchmark's historical-hours policy, checks snapshot rating quality flags, filters addresses, applies the public Breadalbane exclusion, deduplicates by source place ID or fallback identity, sorts on unrounded distance and document key, and limits only after filtering. It does not claim current real-world verification. Cross-midnight/holiday/ambiguous hours remain unknown by policy. Deduplication is heuristic and cannot resolve all real-world identities.

F_top1/top3 can miss relevant records stored elsewhere. The generated answer is explicitly prohibited from claiming dataset-wide absence. F_exhaustive visits all 500 collections, including empty ones; this may be slower. It intentionally removes category-selection coverage as a bottleneck. Its category scores are descriptive only: Milvus output does not control its place selection. Do not present F_exhaustive results as evidence that Milvus improved.

Public explicit type scope makes this a constrained benchmark. General query parsing requires its own held-out natural-query evaluation. Do not silently replace these queries with natural versions while retaining incompatible reference rules.

## 5. Installation: Windows PowerShell

Extract this ZIP so the script exists at:

`C:\Local-Live\LocaleLive_RAG_Lab_v1\prepare_lab.py`

Open PowerShell:

```powershell
$Repo = "C:\Local-Live"
$Kit = "$Repo\LocaleLive_RAG_Lab_v1"
$Work = "$Repo\evaluation_work"
$Python = "$Repo\.venv\Scripts\python.exe"

& $Python "$Kit\tests.py"
if ($LASTEXITCODE -ne 0) { throw "Offline tests failed" }

& $Python "$Kit\audit_references.py" `
  --snapshot "$Repo\datasets\LocaleLive_candidate_v1" `
  --evaluation "$Repo\LocaleLive_Grounded25_v1" `
  --out "$Work\reference_linkage_audit.json"
```

The audit output must use a fresh filename if it already exists. Do not modify a frozen benchmark to make a test pass.

Prepare only A and B initially:

```powershell
foreach ($Variant in @("A", "B_short_query")) {
  & $Python "$Kit\prepare_lab.py" `
    --repo $Repo `
    --variant $Variant `
    --out "$Work\lab\$Variant"
  if ($LASTEXITCODE -ne 0) { throw "Preparation failed: $Variant" }
}
```

Later prepare other variants with the same command and a new output directory. Preparation refuses to overwrite. It copies only Python files, the service description catalog and requirements; `.env`, virtual environments, databases and credentials are not copied. Exact patch guards stop on incompatible source. Do not bypass them.

A new Docker image is not needed for these source-only variants if your existing `local-live-pilot:v1` image contains the same backend dependencies.

## 6. Enter Linux evaluation container

PowerShell:

```powershell
$Benchmark = "$Repo\LocaleLive_Grounded25_v1"
$Snapshot = "$Repo\datasets\LocaleLive_candidate_v1"
docker run --rm -it --platform linux/amd64 `
  --network localelive-eval-net `
  --mount "type=bind,source=$Work,target=/work" `
  --mount "type=bind,source=$Benchmark,target=/benchmark,readonly" `
  --mount "type=bind,source=$Snapshot,target=/snapshot,readonly" `
  --mount "type=bind,source=$Kit,target=/lab,readonly" `
  --entrypoint bash local-live-pilot:v1
```

The MongoDB container must already be running with alias `mongo` on `localelive-eval-net`. This is the network you previously fixed. Do not create a new empty database and assume it contains the snapshot.

Linux:

```bash
python /work/lab/A/runtime/mongo_snapshot.py \
  --snapshot /snapshot \
  --uri mongodb://mongo:27017 \
  --database locale_eval_candidate_v1

read -r -s -p 'GROQ_API_KEY: ' GROQ_API_KEY; printf '\n'; export GROQ_API_KEY
read -r -s -p 'OPENAI_API_KEY: ' OPENAI_API_KEY; printf '\n'; export OPENAI_API_KEY
read -r -s -p 'ORS_API_KEY: ' ORS_API_KEY; printf '\n'; export ORS_API_KEY
export LLM_MODEL='openai/gpt-oss-20b'
export EVAL_ORS_BASE_URL='https://api.heigit.org/openrouteservice'
unset LAB_GENERATOR_TOKENS

python -m venv /tmp/locale-judge
/tmp/locale-judge/bin/python -m pip install \
  -r /work/lab/A/runtime/requirements-judge.txt
```

The supplied dependency file pins DeepEval 4.3.5. Do not upgrade it between experiments. The generator budget uses `max_tokens` through the repository's older Groq/LangChain adapter; if the API rejects it, stop and inspect compatibility instead of silently reverting. This package has not been live-tested with your credentials.

## 7. Run and score an experiment

Define these functions in Linux:

```bash
run_lab() {
  local variant="$1"
  shift
  export LAST_VARIANT="$variant"
  export LAST_RUN="/work/runs/lab_${variant}_$(date -u +%Y%m%d_%H%M%S)"
  local cache="/work/cache/lab_base"
  case "$variant" in C_whitespace|COMBINED) cache="/work/cache/lab_whitespace";; esac
  python "/work/lab/$variant/runtime/run_workflow.py" \
    --backend "/work/lab/$variant/backend" \
    --evaluation /benchmark \
    --out "$LAST_RUN" --cache "$cache" \
    --mongo-uri mongodb://mongo:27017 \
    --database locale_eval_candidate_v1 \
    --mode controlled_iot "$@"
}
score_lab() {
  /tmp/locale-judge/bin/python /lab/score_lab.py \
    --evaluation /benchmark --traces "$1" \
    --out "${1}_scores" --k 3 \
    --judge-model gpt-4.1-mini --allow-provisional
}
```

These cache directories are new. The toolkit adds vector source hashing to the cache signature, so parser changes cannot silently reuse an index built with older parsing. Token-budget changes do not require re-embedding. Do not reuse an old unattested cache from earlier runner versions.

Smoke-test B:

```bash
run_lab B_short_query --ids G01
export B_SMOKE="$LAST_RUN"
python - "$B_SMOKE/G01.json" <<'PY'
import json,sys
x=json.load(open(sys.argv[1]))
for k in ('status','error','route','category_searches','lab_config'):
    print(k, x.get(k))
PY
```

The shell runner can finish while individual queries fail. Inspect trace statuses; a shell exit code alone is not proof that all queries succeeded.

Full B run (fresh directory):

```bash
run_lab B_short_query
export RUN_B="$LAST_RUN"
score_lab "$RUN_B"
```

Score your preserved historical A with this SAME scorer (this makes paid judge calls again):

```bash # currently here in running.
export RUN_A='/work/runs/standard_A_20261129_181409'
/tmp/locale-judge/bin/python /lab/score_lab.py \
  --evaluation /benchmark --traces "$RUN_A" \
  --out "${RUN_A}_lab_scores" --k 3 \
  --judge-model gpt-4.1-mini --allow-provisional
```

Rejudging both A and B with the same implementation/version is cleaner than mixing scoring runs. Preserve the original scores. Before interpreting a comparison, inspect source hashes to confirm the variant starts from A's backend; if it does not, rerun an A replication from the same source.

Compare:

```bash
python /lab/compare_runs.py \
  --a "${RUN_A}_lab_scores" --b "${RUN_B}_scores" \
  --out /work/comparisons/A_vs_B.json
```

Both score outputs must have the same benchmark hash, judge, k and scorer version. The comparator reports paired means on shared scored query IDs, not an invented composite score. Bootstrap intervals are exploratory with only 25 development queries.

You can run deterministic-only scoring before spending judge tokens:

```bash
python /lab/score_lab.py \
  --evaluation /benchmark --traces "$RUN_B" \
  --out "${RUN_B}_retrieval_only" --k 3 --allow-provisional
```

For all later variants, prepare them in PowerShell, then use `run_lab VARIANT` and `score_lab "$LAST_RUN"`. No live backend edit is required. Files are read from the isolated copies.

## 8. Metrics and their denominators

- Hit@1 and Hit@3: first category search, at least one reviewed acceptable category.
- MRR@3: mean of per-query reciprocal rank in first three category results.
- Initial Precision@k/Recall@k: first raw collection retrieval.
- Candidate recall: ordinary recall over union of raw retrieved IDs, no ranking claim.
- Final Precision@k/Recall@k: ordered documents supplied to generation. Structured variants expose IDs directly. Original traces resolve name/address only if the match is unique; ambiguous cases are NOT guessed.
- DeepEval AnswerRelevancyMetric, FaithfulnessMetric, ContextualPrecisionMetric, ContextualRecallMetric: actual answer plus actual final evidence and independently prepared reference, as required.
- Descriptive status counts, latency and LLM token usage. Cached provider calls and different candidate volumes affect latency; do not compare cold and warm timings as equivalent.

Precision@k uses fixed k; missing slots get no relevance credit. Recall uses ALL qualifying reference IDs, so Recall@3 may necessarily be low. There is no preferred-result metric or custom correctness rubric here. These metrics do not independently certify every query constraint or nearest-place ordering. Inspect the selection/rejection ledger and use ordinary regression tests for those behaviors.

For G24/G25, also score k=4 separately (new directory); do not mix k=3 and k=4 means. The first-category metric does NOT prove both requested groups are covered. Inspect each `selection` group and category search; future group-wise standard metrics should define independent intent units before aggregation.

Reviewer answers are scored against the context recorded for the reviewer. Review introduces no new evidence. Judge errors are missing, not zero. Do not select the higher score after retries. Retain original successful scores and only repair missing measurements with documented provenance.

## 9. Fixed-context generation and reviewer experiments

Do not rerun retrieval to isolate a generator budget. Replay the saved G15/G18 generator state using A's original prompt and source:

```bash
export PAIR='/work/replays/budget_pair_01'
mkdir -p "$PAIR"
for ID in G15 G18; do
  python /lab/replay_generation.py \
    --backend /work/lab/A/backend --trace "$RUN_A/$ID.json" \
    --out "$PAIR/tokens2048/$ID.json" --tokens 2048
  python /lab/replay_generation.py \
    --backend /work/lab/A/backend --trace "$RUN_A/$ID.json" \
    --out "$PAIR/tokens4096/$ID.json" --tokens 4096
 done
```

Token counts are explicit here; these are two new generation experiments, not overwritten historical outputs. The API may still truncate at 4096. Check finish_reason and content. No hidden retry is performed.

Repeat for all 25, skipping only traces with no recorded generation state (report exclusions). Save each repeat in a new directory. G21 lacks generation input and cannot participate. Do not substitute reference context for missing retrieved context.

Score paired outputs using `--ids G15 G18` (or the same eligible ID set for full replay):

```bash
for BUDGET in 2048 4096; do
  /tmp/locale-judge/bin/python /lab/score_lab.py \
    --evaluation /benchmark --traces "$PAIR/tokens$BUDGET" \
    --out "$PAIR/scores$BUDGET" --ids G15 G18 --k 3 \
    --judge-model gpt-4.1-mini --allow-provisional
 done
python /lab/compare_runs.py \
  --a "$PAIR/scores2048" --b "$PAIR/scores4096" \
  --out "$PAIR/comparison.json"
```

For a reviewer experiment, use `replay_generation.py --reviewer --tokens 4096` with the same source traces. It stores both `draft_output` and `actual_output`. Compare draft versus revision within the same trace for an exact same-draft review test; `--reviewer` in separate calls regenerates a stochastic draft, so do not claim those different drafts are identical. The package retains both to support manual comparison. End-to-end H_reviewer uses the graph and traces the final revision.

Exact same-draft reviewer comparison for G01:

```bash
export REVIEW_RUN="/work/replays/reviewer_$(date -u +%Y%m%d_%H%M%S)"
python /work/tools/replay_generation_isolated_v1.py \
  --backend /work/lab/A/backend --trace "$RUN_A/G01.json" \
  --out "$REVIEW_RUN/G01.json" --tokens 4096 --reviewer
for STAGE in draft final; do
  /tmp/locale-judge/bin/python /lab/score_lab.py \
    --evaluation /benchmark --traces "$REVIEW_RUN" \
    --out "${REVIEW_RUN}_$STAGE" --ids G01 --answer-stage "$STAGE" \
    --judge-model gpt-4.1-mini --allow-provisional
done
python /lab/compare_runs.py \
  --a "${REVIEW_RUN}_draft" --b "${REVIEW_RUN}_final" \
  --out "${REVIEW_RUN}_comparison.json"
```

The two answers here are the actual draft and its revision from one trace. Repeat on the same eligible query IDs. Judge variability still exists; disclose it.

Replay checks generator/prompt/utils source hashes. It intentionally refuses structured F traces because those use a replacement generation prompt. Do not remove the guard; use graph runs for F/COMBINED or extend replay to their exact prompt with a separate test.

## 10. Structured retrieval experiments: run only after A/B diagnostics

Prepare `F_constraints_top1`, `F_constraints_top3`, `F_exhaustive` in PowerShell using the same prepare command.

Run:

```bash
run_lab F_constraints_top1
export F1="$LAST_RUN"
score_lab "$F1"
run_lab F_constraints_top3
export F3="$LAST_RUN"
score_lab "$F3"
python /lab/compare_runs.py --a "${F1}_scores" --b "${F3}_scores" \
  --out /work/comparisons/F_top1_vs_top3.json
```

F_top1 versus F_top3 isolates candidate-category count within the new branch. A versus F_top1 changes parsing, filtering, ranking, context, generator prompt and ORS use: report it as a branch redesign, NOT evidence for any one component.

Before running exhaustive all 25, smoke-test G01 and record latency. This searches 500 collections per intent and may need a larger explicit `--timeout` than the runner's 900 seconds. A timeout is visible and must not be silently omitted from results.

F_exhaustive is a coverage diagnostic. Its inference code reads public query constraints and snapshot records, not reference answers. Because it implements the benchmark's explicit task policy and was developed using these known queries, strong results are not held-out research evidence.

After independent improvements show promise, prepare/run COMBINED. Compare it with the best component and run removal ablations from that same combined configuration. Current shipped configurations are predefined; do not edit a prepared config after running. Create a new experiment directory/config and record all changes for additional ablations.

## 11. Research reporting

Preserve:
- experiment_manifest.json, backend and runtime source hashes;
- run_manifest.json and per-query traces;
- snapshot/reference hashes;
- scorer version, judge model/version and reasons;
- completion/error counts and scored_n for each metric;
- latency, prompt/completion/reasoning tokens, cold/warm cache status;
- query-level paired changes and intervals.

Do not merge these metrics into a global accuracy percentage. Faithfulness is evidence consistency, not real-world accuracy. G01's unsupported absence statement illustrates judge limitations. Review a balanced sample of high/low scores, disagreements, all failures and all multi-intent cases; ideally have an independent reviewer assess them without seeing variant names.

The final claims must state: controlled internal branch, fixed location/clock, historical snapshot, development-set selection, rule-based explicit query grammar for F, external providers, and the references' approval status. Full production-agent claims require separate routing and live/external-source evaluations.

## 12. Validation performed for this delivery

- Nine offline tests covering parsing, constraints, unknown hours, duplicate conflicts, metrics and ambiguity handling.
- Parsed all 25 provided public query strings and compared extracted constraints with their specifications.
- Offline exhaustive selection on the supplied 31,619 retained documents matched all 25 existing eligible-ID and preferred-ID sets.
- Prepared isolated source variants and syntax-checked code.

The exhaustive match is consistency with the existing benchmark policy, NOT independent validation of the benchmark. No live MongoDB, Milvus, Docker, Groq, OpenAI or DeepEval API execution was performed here. Local G01 smoke tests are required before paid full runs. See OFFLINE_VALIDATION.json.

## Sources

- DeepEval contextual precision: https://deepeval.com/docs/metrics-contextual-precision
- DeepEval contextual recall: https://deepeval.com/docs/metrics-contextual-recall
- DeepEval answer relevancy: https://deepeval.com/docs/metrics-answer-relevancy
- DeepEval faithfulness: https://deepeval.com/docs/metrics-faithfulness
- Groq reasoning parameters: https://console.groq.com/docs/reasoning
- Groq API reference: https://console.groq.com/docs/api-reference
- RRF, Cormack et al., SIGIR 2009: https://research.google/pubs/reciprocal-rank-fusion-outperforms-condorcet-and-individual-rank-learning-methods/
- ARES, NAACL 2024 (component evaluation and judge limitations): https://aclanthology.org/2024.naacl-long.20/

These sources support the methods/metric definitions; they do not certify this implementation's performance.
