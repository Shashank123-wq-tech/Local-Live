# LocaleLive
### Agentic AI Search for Local Services

> Find places across Toronto through natural language.

**Live Demo**: [localelive.vercel](https://frontend-local-live.vercel.app/)  
**Documentation**: [Documentation_local_live](https://drive.google.com/file/d/1SmB8mXG17MLj4SZw6bm3Qth__44GBIXc/view?usp=sharing)

LocaleLive is an AI-powered local search application. Ask for a service in ordinary language, and the application interprets the request, searches place data, and returns relevant results with location context.

## Problem Statement

Local-service search requires more than matching a query to a business category. A request such as “Find three dog parks within five kilometres” requires the system to understand the service, identify relevant places, enforce the geographic boundary, rank qualifying records, and explain the results using supported facts. Additional requirements such as minimum ratings, opening hours, and multiple service groups make the task more demanding.

A fluent answer can conceal a retrieval failure: the system may search the wrong category, discard eligible places too early, or conclude that no results exist after examining incomplete evidence. Missing information about hours or occupancy can also become an unsupported recommendation if it is interpreted as a confirmed fact.

**LocaleLive addresses the problem of turning natural-language local-service requests into traceable, geographically relevant recommendations, while separating evidence retrieval, constraint handling, answer generation, and response review.**

**Tags:** `agentic-ai` · `retrieval-augmented-generation` · `local-service-search` · `semantic-search` · `geospatial-search` · `langgraph` · `milvus-lite` · `mongodb` · `fastapi` · `deepeval` · `ai-evaluation`

## Approach: From User Intent to Evidence-Based Recommendations

The design breaks the task into independently inspectable stages:

1. **Interpret the request.** Identify the requested services, available location information, and supported constraints. In the controlled experiments, fixed anchors and explicit benchmark specifications supply these inputs; unrestricted extraction is a separate capability to evaluate.
2. **Discover service categories.** Embed a focused service query and compare it with service descriptions in Milvus Lite. Category similarity identifies where to search; it does not establish that an individual place qualifies.
3. **Retrieve geographic candidates.** Query MongoDB for records in the selected collections and location scope. The experimental configurations compare one category, three categories, and an exhaustive collection-search diagnostic.
4. **Apply constraints before limiting results.** Check service type, distance, stored ratings, explicitly supported hours, and identity rules. Deduplicate and rank eligible places before selecting the requested result count.
5. **Prepare evidence for generation.** Supply selected place facts and computed distances. Keep verbose audit metadata in the trace rather than unnecessarily expanding the model prompt.
6. **Generate and review.** Produce a response from the selected evidence and apply the configured reviewer. Distinguish insufficient retrieved evidence from a verified absence of qualifying places.
7. **Evaluate each stage.** Record category rankings, candidate and selected document IDs, generation context, answers, and failures. Compare retrieval measurements and DeepEval scores using a versioned snapshot and reference set.

## Full System Architecture

The following design connects the application interface, agent workflow, internal retrieval pipeline, external tools, and evaluation layer. It introduces the improved internal design evaluated in the experiments; it does not imply that every experimental change is already active in the live deployment.

### Application and Agent Flow

```mermaid
graph TD
    USER["User query and location"] --> FRONTEND["Next.js interface and Clerk authentication"]
    FRONTEND --> API["FastAPI backend"]
    API --> CLASSIFIER["Assistant and classifier"]

    CLASSIFIER -->|Internal service search| RETRIEVER["Internal retrieval pipeline"]
    CLASSIFIER -->|External search| EXTERNAL["Google Maps and web search"]
    CLASSIFIER -->|Direct response| RESPONSE["Response to interface"]

    RETRIEVER --> EVIDENCE["Selected evidence"]
    EXTERNAL --> EVIDENCE
    EVIDENCE --> GENERATOR["Generator"]
    GENERATOR --> REVIEWER["Reviewer"]

    REVIEWER -->|Return answer| RESPONSE
    REVIEWER -.-> GENERATOR

    ROUTING["OpenRouteService"] -.-> RETRIEVER
    RESPONSE --> DISPLAY["Service details and Mapbox display"]
```

Dotted arrows indicate optional response refinement and travel-time integration, depending on configuration.

### Improved Internal Retrieval and Evaluation Flow

```mermaid
graph TD
    QUERY["Service request and location constraints"] --> SEARCH["Focused category search"]
    SEARCH --> VECTOR["Embeddings and Milvus Lite ranking"]
    VECTOR --> POLICY["Top 1, top 3, or exhaustive collection search"]

    POLICY --> DATABASE["MongoDB candidate retrieval"]
    SNAPSHOT["Frozen retained snapshot"] -->|Evaluation database import| DATABASE

    DATABASE --> FILTER["Type, radius, rating, hours and identity checks"]
    FILTER --> SELECT["Deduplicate, rank and select per service group"]
    SELECT --> CONTEXT["Selected facts and computed distances"]

    CONTEXT --> GENERATION["Generation and configured review"]
    GENERATION --> OUTPUT["Answer and execution trace"]
    OUTPUT --> EVALUATION["Retrieval metrics and DeepEval"]

    REFERENCES["Reference evidence and answers"] -->|Scoring only| EVALUATION
```

**Evaluation boundary:** Controlled internal experiments use the frozen retained snapshot and bypass autonomous external routing. Their reference records are intended for independent review and remain marked unreviewed in the reported results. Reference answers must never enter the generation prompt. Straight-line benchmark distances are distinct from road-travel estimates, and snapshot fields do not certify live business conditions. The recorded Milvus Lite experiments use `AUTOINDEX`; this architecture does not claim a successful local HNSW implementation.

## Tool and Framework Licenses

The table summarizes upstream licenses for the named components. Links point to official license sources. This is an introductory inventory, not a version-pinned audit of every direct and transitive dependency; the notices accompanying the installed releases remain authoritative.

| Tool or framework | License or governing terms | Scope |
|---|---|---|
| Python | [PSF License Agreement and included notices](https://docs.python.org/3/license.html) | Language runtime |
| FastAPI | [MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE) | Backend framework |
| LangGraph | [MIT](https://github.com/langchain-ai/langgraph/blob/main/LICENSE) | Agent orchestration library |
| LangChain | [MIT](https://github.com/langchain-ai/langchain/blob/master/LICENSE) | LLM integration library |
| Milvus Lite | [Apache-2.0](https://github.com/milvus-io/milvus-lite/blob/main/LICENSE) | Local vector database |
| DeepEval | [Apache-2.0](https://github.com/confident-ai/deepeval/blob/main/LICENSE.md) | Evaluation framework; judge API access is separate |
| Next.js | [MIT](https://github.com/vercel/next.js/blob/canary/license.md) | Frontend framework |
| React | [MIT](https://github.com/facebook/react/blob/main/LICENSE) | UI library |
| TypeScript | [Apache-2.0](https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt) | Language tooling |
| Tailwind CSS | [MIT](https://github.com/tailwindlabs/tailwindcss/blob/main/LICENSE) | Styling framework |
| MongoDB Community Server | [SSPL v1](https://www.mongodb.com/legal/licensing/server-side-public-license) | Database server; MongoDB Atlas access has separate service terms |
| PostgreSQL | [PostgreSQL License](https://www.postgresql.org/about/licence/) | Database software where configured |
| Docker Compose | [Apache-2.0](https://github.com/docker/compose/blob/main/LICENSE) | Container orchestration tooling |
| Docker Desktop | [Docker Subscription Service Agreement](https://www.docker.com/legal/docker-subscription-service-agreement/) | Desktop product; not covered solely by Compose's license |
| Mapbox GL JS | [Version-dependent Mapbox license and service terms](https://github.com/mapbox/mapbox-gl-js/blob/main/LICENSE.txt) | Current releases use Mapbox terms; versions 1.13 and earlier use BSD-3-Clause |

**Hosted APIs and model access:** Groq, Hugging Face Inference, Clerk, MongoDB Atlas, Google Maps, OpenRouteService, Tavily, and the OpenAI judge API require their respective service agreements. An SDK's open-source license does not replace those agreements. Model weights and dataset redistribution rights must be checked separately for the exact model and data source used.

**LocaleLive project license:** No project license is specified in the supplied document. This component inventory does not assign a license to LocaleLive or its dataset; any repository license and retained upstream notices must be considered separately.

---


## What the Application Does

- Accepts natural-language requests for local services.
- Uses a multi-agent workflow to classify requests, retrieve relevant places, generate an answer, and review the response.
- Uses semantic search over service descriptions with Hugging Face embeddings and Milvus Lite.
- Stores place records in MongoDB Atlas and supports location-based retrieval.
- Uses routing, maps, and web search integrations where configured.


## Toronto Dataset

The Toronto dataset is prepared from public place records and mapped to the service categories used by the application.

The preparation workflow includes:

- Filtering place records against the selected Bengaluru boundary.
- Mapping source categories to the application’s service categories.
- Reviewing suspicious category assignments and duplicate candidates.
- Preserving source identifiers and provenance where available.
- Keeping missing ratings, opening hours, and occupancy as unknown rather than inventing values.

Dataset counts, quality metrics, and category coverage should be added here after the final MongoDB import and validation. Do not treat source confidence as a business rating or verified operating status.

## Agent Workflow

A query flows through the application’s agent graph:

1. **Classifier** identifies whether the user is greeting, searching for a service, or asking a general question.
2. **Retriever** searches the local place data using service and location information.
3. **External search** uses configured integrations for open-ended questions or areas without local records.
4. **Generator** prepares a response based on retrieved context.
5. **Reviewer** checks the response and can request refinement before it is returned.

The graph and prompts are implemented in the backend’s graph and agent modules.

## Technology

| Layer | Technology |
|---|---|
| Frontend | Next.js 15, React 18, TypeScript, Tailwind CSS |
| Authentication | Clerk |
| Map display | Mapbox GL |
| Backend API | Python 3.11, FastAPI |
| Agent workflow | LangGraph and LangChain |
| Language model | Groq |
| Place database | MongoDB Atlas |
| Vector database | Milvus Lite |
| Embeddings | Hugging Face Inference API |
| Routing | OpenRouteService |
| Web search | Tavily |
| Containerization | Docker and Docker Compose |

## Repository Layout

```text
.
├── backend/
│   ├── src/
│   │   ├── agents/
│   │   ├── graph_init.py
│   │   └── agents_prompt.py
│   ├── requirements_pip.txt
│   └── Dockerfile
├── frontend/
│   ├── app/
│   ├── components/
│   ├── package.json
│   └── Dockerfile
├── infra/
│   ├── ARCHITECTURE.md
│   └── ...
├── docker-compose.yml
└── README.md
```

Adjust this tree if your checked-out repository has different paths.

## Configuration

Create backend and frontend environment files from the example files. Use real values locally and store production secrets in a secure environment on AWS. Do not commit `.env` files or real API keys.

### Backend environment

```dotenv
GROQ_API_KEY=
LLM_MODEL=

MONGODB_URL=
POSTGRES_URL=

HF_API_KEY=
MILVUS_DB_PATH=/data/milvus/milvus.db

GOOGLE_MAPS_API_KEY=
ORS_API_KEY=
TAVILY_API_KEY=

CLERK_JWKS_URL=
CORS_ORIGINS=http://localhost:3000
ENVIRONMENT=development
LOG_LEVEL=INFO

LANGCHAIN_API_KEY=
LANGCHAIN_TRACING_V2=false
```

Set `CORS_ORIGINS` to the deployed frontend origin in production, for example:

```dotenv
CORS_ORIGINS=https://app.example.com
ENVIRONMENT=production
```

### Frontend environment

```dotenv
NEXT_PUBLIC_BACKEND_URL=http://localhost:8001
NEXT_PUBLIC_MAPBOX_TOKEN=
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=
CLERK_SECRET_KEY=

NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in
NEXT_PUBLIC_CLERK_SIGN_UP_URL=/sign-up
NEXT_PUBLIC_CLERK_SIGN_IN_FALLBACK_REDIRECT_URL=/
NEXT_PUBLIC_CLERK_SIGN_UP_FALLBACK_REDIRECT_URL=/
```

`NEXT_PUBLIC_*` values are embedded in the frontend during `next build`. Set the production backend URL, Mapbox token, and Clerk publishable key before building the production frontend image. Keep `CLERK_SECRET_KEY` private and provide it only to the running frontend server.

For production, use the Clerk keys and JWKS URL from the same production Clerk instance.

## Local Development with Docker

Prerequisites:

- Docker Desktop with Docker Compose enabled.
- Backend and frontend environment files populated.
- Access to the required external services and databases.

From the repository root, start the application:

```powershell
docker compose up --build -d
```

Check container status:

```powershell
docker compose ps
```

Follow logs:

```powershell
docker compose logs -f
```

Open the application and API documentation:

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8001`
- API docs: `http://localhost:8001/docs`

Stop the stack:

```powershell
docker compose down
```

If your Compose file has a different name, pass it with `-f`, for example:

```powershell
docker compose -f docker-compose.local.yml up --build -d
```

## Production Deployment on AWS with Docker(Next Step: In Progress)

This deployment uses an AWS EC2 instance to run Docker containers. A reverse proxy handles public HTTPS traffic and routes requests to the frontend and backend containers.

### 1. Prepare AWS

Create an EC2 instance with a supported Linux image and install Docker Engine and the Docker Compose plugin.

Configure the instance security group to allow:

| Port | Source | Use |
|---|---|---|
| 22 | Your current IP only | SSH administration |
| 80 | `0.0.0.0/0` and `::/0` | HTTP and certificate validation |
| 443 | `0.0.0.0/0` and `::/0` | HTTPS application traffic |

Do not expose the frontend or backend container ports publicly when a reverse proxy is used.

Allocate and associate an Elastic IP with the instance so its public address remains stable.

### 2. Configure DNS

Use a domain you own and can edit. Create DNS records that point your application hostnames to the Elastic IP:

| Record type | Host | Value |
|---|---|---|
| A | `app` | Your EC2 Elastic IP |
| A | `api` | Your EC2 Elastic IP |

The example hostnames become:

- Frontend: `https://app.example.com`
- Backend: `https://api.example.com`

Replace `example.com` with your registered domain. DNS can be managed by your domain registrar or Route 53.

### 3. Configure the reverse proxy

Use a reverse proxy such as Caddy to send each hostname to the correct Docker service. For example:

```caddyfile
app.example.com {
    reverse_proxy frontend:3000
}

api.example.com {
    reverse_proxy backend:8000
}
```

The service names and internal ports must match your Docker Compose configuration. Caddy can obtain and renew HTTPS certificates when the DNS records are correct and ports 80 and 443 reach the proxy.

### 4. Set production variables

Set the frontend production values before building:

```dotenv
NEXT_PUBLIC_BACKEND_URL=https://api.example.com
NEXT_PUBLIC_MAPBOX_TOKEN=
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=
CLERK_SECRET_KEY=
```

Set backend production values:

```dotenv
CORS_ORIGINS=https://app.example.com
CLERK_JWKS_URL=
ENVIRONMENT=production
```

Add all remaining backend credentials required by the application. Do not put backend secrets in the frontend image or in `NEXT_PUBLIC_*` variables.

### 5. Configure Clerk production

In the Clerk dashboard:

1. Create or select the production instance.
2. Set the application domain to the frontend hostname.
3. Add the DNS records Clerk provides at the active DNS provider.
4. Verify the domain in Clerk.
5. Copy the production publishable key, secret key, and JWKS URL into the correct frontend or backend settings.
6. Add the frontend domain to the backend CORS origins.

The frontend and backend must use configuration from the same Clerk production instance.

### 6. Build and start the containers

Copy the repository to EC2 using your chosen deployment workflow. From the directory containing the production Docker Compose file:

```bash
docker compose build
docker compose up -d
docker compose ps
```

Review logs if a service does not start:

```bash
docker compose logs --tail=200
```

After changing frontend `NEXT_PUBLIC_*` variables, rebuild the frontend image:

```bash
docker compose build --no-cache frontend
docker compose up -d frontend
```

### 7. Verify the deployment

Check each item:

- `https://app.example.com` loads with a valid certificate.
- `https://api.example.com/docs` responds if public API documentation is enabled.
- Sign-up and sign-in work through the production Clerk instance.
- An authenticated search request reaches the backend.
- The backend can connect to MongoDB Atlas, PostgreSQL, Milvus, and configured external APIs.
- Logs contain no missing environment variables or database connection errors.

## Operational Notes

- Keep MongoDB Atlas network access restricted to the deployment’s required source addresses.
- Persist Milvus data using a Docker volume if it must survive container recreation.
- Back up databases and configuration separately from the application container.
- Monitor container health, disk usage, memory usage, and external API limits.
- Avoid logging API keys, authentication tokens, or full database connection strings.
- Do not mark a place as verified open when operating status is unknown.
- Do not fabricate ratings, opening hours, or occupancy values when the source has no value.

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

## Reference

LocaleLive draws on the Methodology:

Elewah, A., Elgazzar, K., & Elnaffar, S. (2025). **Agentic Search Engine for Real-Time Internet of Things Data.** *Sensors, 25*(19), 5995. https://doi.org/10.3390/s25195995

The experimental results reported in this repository are from LocaleLive’s own evaluations, not those of the referenced paper.

## Author
SHASHANK - DIXIT
