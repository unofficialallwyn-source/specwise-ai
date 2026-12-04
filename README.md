# SpecWise AI

SpecWise AI is a Requirement-to-User-Story Copilot for Product Owners, Business Analysts, and software teams.

It converts rough client requirements into structured Product Owner-ready output, including feature summaries, functional requirements, non-functional requirements, epics, user stories, acceptance criteria, open questions, assumptions, risks, dependencies, and test scenarios.

---

## Why this project exists

Client inputs often arrive as messy emails, meeting notes, short feature ideas, or incomplete requirement statements. Product Owners and Business Analysts then spend time turning that input into delivery-ready artifacts.

SpecWise AI helps speed up that early analysis step by producing a structured first draft that teams can review, refine, and convert into backlog items.

---

## Core features

- Paste a rough requirement into a Streamlit UI
- Generate a complete Product Owner-ready document
- Extract functional and non-functional requirements
- Identify user roles
- Generate epics linked to the requirements they cover
- Generate user stories linked to an epic, each with its own acceptance criteria
- Identify open questions, assumptions, risks, and dependencies
- Generate test scenarios linked to the stories they cover
- Traceability matrix: requirement → epic → user story → test scenario
- Automatic quality check after every generation
- Pydantic-validated structured LLM output with stable IDs (`FR-1`, `EP-1`, `US-1`, `TS-1`)
- Independent steps run in parallel, with live progress in the UI
- View token usage by LangGraph node, isolated per run
- Download the final output as Markdown
- Bring-your-own-key LLM configuration
- Configurable LLM provider with `openai` and `openai_compatible` modes
- Centralized runtime configuration
- Non-secret settings externalized in `config/specwise.properties`
- Secrets kept outside source control in `.env` or environment variables
- Structured application logging
- Friendly error handling for missing keys, malformed AI responses, and LLM failures
- Automated tests for deterministic non-LLM modules
- Streamlit deployment configuration
- GitHub Actions workflow for tests

---

## Tech stack

| Area | Technology |
|---|---|
| Language | Python |
| UI | Streamlit |
| Agent workflow | LangGraph |
| LLM integration | LangChain + langchain-openai |
| Default model provider | OpenAI |
| Compatible provider mode | OpenAI-compatible chat endpoints |
| Secret config | `.env` / environment variables / deployment secrets |
| Non-secret config | `config/specwise.properties` |
| Testing | pytest |
| CI | GitHub Actions |
| State model | TypedDict + pydantic output models |
| Logging | Python logging |

---

## Architecture

```text
Streamlit UI
    |
    v
Runtime Config + Provider Validation
    |
    v
Compiled LangGraph app
    |
    v
Requirement Intake (input checks)
    |
    v
Requirement Extractor
    |
    +----------------------------+------------------------------+
    |                            |                              |
    v                            v                              v
Role Identifier            Gap Detector            Risk and Assumption Analyzer
    |                            |                              |
    v                            |                              |
Epic Generator                   |                              |
    |                            |                              |
    v                            |                              |
User Story Generator             |                              |
    |                            |                              |
    v                            |                              |
Acceptance Criteria Generator    |                              |
    |                            |                              |
    v                            |                              |
Test Scenario Generator          |                              |
    |                            |                              |
    +----------------------------+------------------------------+
    |
    v
Final Output Formatter (waits for all branches)
    |
    v
Quality Check
```

See the detailed architecture notes in [`docs/architecture.md`](docs/architecture.md).

---

## Project structure

```text
specwise-ai/
├── .env.example
├── .github/
│   └── workflows/
│       └── tests.yml
├── .streamlit/
│   └── config.toml
├── app.py
├── config/
│   └── specwise.properties
├── docs/
│   ├── architecture.md
│   ├── deployment.md
│   ├── demo-script.md
│   ├── llm-configuration.md
│   └── screenshots/
│       └── placeholder.txt
├── pytest.ini
├── README.md
├── requirements.txt
├── src/
│   ├── app_logging.py
│   ├── config.py
│   ├── exceptions.py
│   ├── formatter.py
│   ├── graph_builder.py
│   ├── llm_config.py
│   ├── models.py
│   ├── nodes.py
│   ├── state.py
│   ├── token_logger.py
│   ├── utils.py
│   └── validation.py
└── tests/
    ├── conftest.py
    ├── test_app.py
    ├── test_config.py
    ├── test_formatter.py
    ├── test_graph.py
    ├── test_llm_config.py
    ├── test_nodes.py
    ├── test_token_logger.py
    ├── test_utils.py
    └── test_validation.py
```

---

## Bring your own LLM key

SpecWise AI does not include any provider key. To run the app, clone the repository and provide your own key in `.env`, Codespaces secrets, or your deployment platform's secret settings.

Supported provider modes:

| Provider value | Purpose |
|---|---|
| `openai` | Default OpenAI provider |
| `openai_compatible` | Any OpenAI-compatible chat endpoint with a custom base URL |

Default configuration in `config/specwise.properties`:

```properties
SPECWISE_LLM_PROVIDER=openai
SPECWISE_LLM_API_KEY_ENV=OPENAI_API_KEY
SPECWISE_LLM_BASE_URL=
SPECWISE_MODEL=gpt-4o
```

For OpenAI-compatible providers:

```properties
SPECWISE_LLM_PROVIDER=openai_compatible
SPECWISE_LLM_API_KEY_ENV=CUSTOM_LLM_KEY
SPECWISE_LLM_BASE_URL=https://your-provider.example.com/v1
SPECWISE_MODEL=your-model-name
```

Then configure the matching secret in `.env` or deployment secrets:

```bash
CUSTOM_LLM_KEY=your_provider_key_here
```

See [`docs/llm-configuration.md`](docs/llm-configuration.md) for full configuration details.

---

## How the workflow works

1. The user enters a rough requirement in the Streamlit app.
2. `app.py` checks the input length, validates runtime configuration and streams the compiled LangGraph workflow, showing each step as it finishes.
3. `requirement_intake` validates and preserves the original requirement.
4. Each LLM node receives only the fields it needs, reducing token usage.
5. Each LLM response is validated against a pydantic model (`src/models.py`), using native structured output where the provider supports it and a JSON prompt otherwise.
6. Nodes assign stable IDs and drop references to IDs that do not exist, so links between requirements, epics, stories and tests are always valid.
7. Gap detection and risk analysis run in parallel with the story chain.
8. Token usage is recorded per node in the run's own state.
9. The final formatter builds the Markdown document, including per-story acceptance criteria and a traceability matrix.
10. `quality_check` reports missing sections, stories without acceptance criteria or tests, and uncovered requirements.
11. The UI displays the result in tabs and provides a Markdown download.

---

## Production hardening included

### Error handling

SpecWise AI includes custom exception classes for predictable failures:

- `ConfigurationError`
- `LLMInvocationError`
- `LLMResponseParseError`
- `InputValidationError`

LLM calls have a single retry layer: the provider client is created with `max_retries=0` and each node retries up to `SPECWISE_LLM_MAX_RETRIES` times, for both provider failures and invalid output. Every attempt is logged.

The Streamlit UI shows user-friendly messages while technical details are logged for debugging.

### Logging

Structured logs are written for important runtime events, including:

- Request received
- Node execution started
- Node execution completed
- Node execution failed
- Token usage recorded
- JSON parse failure
- Validation checks

### Configuration

Runtime configuration is centralized in `src/config.py`.

SpecWise AI separates configuration into two categories:

| Type | Location | Should be committed? |
|---|---|---:|
| Secrets | `.env`, environment variables, or deployment secrets | No |
| Non-secret runtime settings | `config/specwise.properties` | Yes |

Configuration is resolved using this priority:

```text
1. Environment variable / .env
2. config/specwise.properties
3. Safe default inside src/config.py
```

---

## Setup

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd specwise-ai
```

### 2. Create a virtual environment

On macOS/Linux:

```bash
python -m venv .venv
source .venv/bin/activate
```

On Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure your provider key

Create a `.env` file from the example:

```bash
cp .env.example .env
```

Then add your own provider key:

```bash
OPENAI_API_KEY=your_provider_key_here
```

Do not commit `.env`.

### 5. Optional: adjust runtime settings

Edit:

```text
config/specwise.properties
```

For example, to generate more user stories, update:

```properties
SPECWISE_MAX_USER_STORIES=8
```

Other useful settings:

| Setting | Default | Purpose |
|---|---|---|
| `SPECWISE_MAX_AC_PER_STORY` | `3` | Acceptance criteria per user story |
| `SPECWISE_MAX_INPUT_CHARS` | `6000` | Longest requirement accepted |
| `SPECWISE_STRUCTURED_OUTPUT` | `auto` | `auto` uses native structured output for `openai` and JSON prompts for `openai_compatible`; `on`/`off` force either |

Then restart the Streamlit app so the cached configuration reloads.

### 6. Run the app

```bash
python -m streamlit run app.py
```

For GitHub Codespaces:

```bash
python -m streamlit run app.py --server.port 8501 --server.address 0.0.0.0
```

---

## Testing

Run the automated test suite:

```bash
pytest
```

The tests cover:

- Configuration loading and override priority
- LLM provider validation and the single retry layer
- JSON parsing and JSON parse failures
- End-to-end graph runs with a fake LLM, in both structured and JSON modes
- ID linking, limits and input validation in each node
- Parallel branches and concurrent runs keeping token usage separate
- Final Markdown formatting and the traceability matrix
- Quality report rules
- The Streamlit UI, using Streamlit's `AppTest`

The tests do not call any live LLM provider. `tests/conftest.py` provides a `FakeLLM` that returns canned responses per graph step and can simulate provider errors and invalid output.

GitHub Actions runs the test suite on pushes and pull requests to `main`.

---

## Deployment

See [`docs/deployment.md`](docs/deployment.md) for the full deployment guide.

Minimum deployment checklist:

1. Push code to GitHub.
2. Confirm GitHub Actions tests pass.
3. Deploy `app.py` to Streamlit Community Cloud or another hosting platform.
4. Configure the provider key as a deployment secret.
5. Run a smoke test using one of the sample requirements.

Streamlit theme and deployment defaults are configured in:

```text
.streamlit/config.toml
```

---

## Demo and portfolio assets

Use these files to prepare the project for GitHub, LinkedIn, or interviews:

| File | Purpose |
|---|---|
| `docs/architecture.md` | Technical architecture explanation |
| `docs/deployment.md` | Deployment and smoke-test instructions |
| `docs/llm-configuration.md` | Bring-your-own-key provider configuration |
| `docs/demo-script.md` | Demo walkthrough and interview explanation |
| `docs/screenshots/placeholder.txt` | Screenshot checklist |

Recommended public positioning:

```text
Live demo access is restricted to control provider usage. The source code is available for self-hosting with your own LLM key.
```

---

## Example input

```text
Build an online appointment booking system where customers can search available slots, book appointments, receive confirmation, and admins can manage availability.
```

---

## Example output sections

SpecWise AI generates a Markdown document with these sections:

1. Feature Summary
2. Functional Requirements
3. Non-Functional Requirements
4. Epics (with the requirements they cover)
5. User Stories and Acceptance Criteria (criteria nested under each story)
6. Open Questions
7. Assumptions
8. Risks
9. Dependencies
10. Test Scenarios (with the stories they cover)
11. Traceability Matrix

---

## Token optimization strategy

SpecWise AI avoids sending the full state to every LLM call. Each node receives only the fields needed for that task.

Examples:

- `role_identifier` receives feature summary and functional requirements.
- `acceptance_criteria_generator` receives only user story IDs and text.
- `test_scenario_generator` receives user stories and acceptance criteria.

This keeps prompts smaller, reduces cost, and makes the workflow easier to debug.

---

## Known gaps and remediation plan

This section records the gaps found during a code review of the MVP (December 2026) and how each one is being addressed. Progress is tracked here and in the linked pull request instead of an external tracker.

### Gaps identified

| # | Gap | Impact |
|---|---|---|
| 1 | Acceptance criteria are generated as one flat list for the whole document (capped at 5 in total), not per user story. | Stories cannot be handed to a team as-is; most stories end up with no criteria of their own. |
| 2 | Requirements, epics and user stories are plain strings with no IDs or links between them. | No traceability from requirement to epic to story to test, which also blocks any future backlog export. |
| 3 | `src/validation.py` exists but is never called by the app, and nothing checks the quality of LLM output. | Incomplete or empty sections reach the user silently. |
| 4 | Token usage is stored in a module-level global list. | On a shared deployment, concurrent users can see or mix each other's token numbers. |
| 5 | Retries are stacked: the node loop retries and the OpenAI client also retries internally. | A single failing step can make up to about 9 provider calls with the default settings, adding cost and latency. |
| 6 | All nine steps run strictly one after another, and the UI only shows progress at the very end. | Slow generations with no feedback while the user waits. |
| 7 | `pydantic` is listed but unused, dependencies are unpinned, and input length is unlimited. | LLM output shape is not enforced, builds are not reproducible, and very long inputs can blow up cost or context. |

### Solutions

**Batch 1: Structured, traceable output (gaps 1, 2, 7)**

- Add pydantic models (`src/models.py`) for requirements (`FR-1`, `NFR-1`), epics (`EP-1`), user stories (`US-1`), per-story acceptance criteria and test scenarios.
- Ask the LLM for structured output with LangChain's `with_structured_output`, with the existing JSON parser kept as a fallback for OpenAI-compatible endpoints that do not support it. Every response is validated against the pydantic model.
- Generate acceptance criteria per user story, limited by the new `SPECWISE_MAX_AC_PER_STORY` setting.
- Link epics to requirement IDs, stories to an epic, and test scenarios to the story IDs they cover.
- Nest acceptance criteria under each story in the Markdown output and add a traceability table (requirement → epic → story → test scenarios).

**Batch 2: Reliability (gaps 3, 4, 5)**

- Run `validate_specwise_result` after every generation and show a quality report in the UI (missing sections, stories without acceptance criteria, unlinked items).
- Track token usage per run inside the graph state instead of a global list, so concurrent sessions are isolated.
- Keep a single retry layer: the OpenAI client is created with `max_retries=0` and the node loop owns retries and logging.
- Add tests for the graph using a fake LLM, so CI never calls a real provider.

**Batch 3: Speed and hygiene (gaps 6, 7)**

- Run independent steps in parallel: gap detection and risk analysis run alongside the epic → story → acceptance criteria chain.
- Stream graph progress to the UI so each completed step is shown live.
- Pin dependency versions in `requirements.txt`.
- Reject inputs longer than the new `SPECWISE_MAX_INPUT_CHARS` setting with a friendly message.

### Status

| Batch | Status |
|---|---|
| Batch 1: Structured, traceable output | Done |
| Batch 2: Reliability | Done |
| Batch 3: Speed and hygiene | Done |

---

## Roadmap

Potential future enhancements:

- Jira export
- Confluence export
- PDF download
- Requirement comparison
- Meeting transcript to PRD
- File upload support
- Multi-language output
- Human review checkpoints
- Edit or regenerate a single section
- Evaluation set of sample requirements to measure output quality over time
- FastAPI backend
- Authentication for hosted deployments
- Additional native provider integrations

---

## Portfolio positioning

This project demonstrates:

- AI product thinking
- LangGraph workflow design
- LLM response parsing
- Configurable provider architecture
- Bring-your-own-key deployment model
- Token optimization
- Streamlit productization
- Runtime configuration management
- Externalized properties configuration
- Structured logging
- Error handling
- Automated testing
- CI workflow setup
- Deployment readiness
- GitHub-based development workflow

SpecWise AI is designed as a practical AI Product Owner assistant, not just a simple chatbot demo.
