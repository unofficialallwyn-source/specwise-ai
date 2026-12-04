# SpecWise AI Architecture

SpecWise AI is designed as a modular AI workflow application. The goal is to convert rough client requirements into Product Owner-ready delivery artifacts.

## High-level architecture

```text
User
  |
  v
Streamlit UI (`app.py`)
  |
  v
Runtime Config + Validation
  |
  v
Configured LLM Provider
  |
  v
Compiled LangGraph Workflow (`src/graph_builder.py`)
  |
  v
LLM Nodes (`src/nodes.py`)
  |
  v
Formatter (`src/formatter.py`)
  |
  v
PO-ready Markdown Output
```

## Main components

| Component | Responsibility |
|---|---|
| `app.py` | Streamlit UI, user input, status messages, tabs, download, runtime config summary, friendly error handling |
| `src/config.py` | Loads environment variables, `.env`, properties file values, defaults, and provider settings |
| `config/specwise.properties` | Non-secret runtime settings such as provider, model, retry count, base URL, and output limits |
| `.env.example` | Example bring-your-own-key setup for local users |
| `src/llm_config.py` | Validates provider configuration and creates the configured chat model client |
| `src/graph_builder.py` | Defines the LangGraph nodes, parallel branches and join, and compiles the app |
| `src/models.py` | Pydantic models every LLM response is validated against |
| `src/nodes.py` | Contains the LLM and non-LLM node functions |
| `src/utils.py` | JSON parsing, compact JSON serialization, list normalization, state text extraction |
| `src/token_logger.py` | Builds per-node token usage rows that are stored in each run's graph state |
| `src/formatter.py` | Converts final graph state into Markdown output |
| `src/validation.py` | Validates generated output and builds the quality report shown in the UI (`quality_check` node) |
| `tests/` | Automated tests for non-LLM logic and runtime configuration validation |

## LangGraph flow

```text
START
  |
  v
requirement_intake
  |
  v
requirement_extractor
  |---------------------------|-----------------------------|
  v                           v                             v
role_identifier          gap_detector          risk_assumption_analyzer
  |                           |                             |
  v                           |                             |
epic_generator                |                             |
  |                           |                             |
  v                           |                             |
user_story_generator          |                             |
  |                           |                             |
  v                           |                             |
acceptance_criteria_generator |                             |
  |                           |                             |
  v                           |                             |
test_scenario_generator       |                             |
  |---------------------------|-----------------------------|
  v
final_output_formatter   (runs once all three branches finish)
  |
  v
quality_check
  |
  v
END
```

`gap_detector` and `risk_assumption_analyzer` only need the extracted requirements, so they run alongside the story chain. Every LLM node appends its token usage to `token_usage` in the state, which uses an `operator.add` reducer so parallel nodes can write to it safely.

## Structured output and IDs

Each LLM node validates its response against a pydantic model in `src/models.py`:

- With `SPECWISE_STRUCTURED_OUTPUT=auto` (default), the `openai` provider uses native structured output (tool calling). `openai_compatible` providers use a JSON prompt, which is parsed and then validated.
- Nodes assign the IDs themselves (`FR-n`, `NFR-n`, `EP-n`, `US-n`, `TS-n`) and drop references to IDs that do not exist, so links are always valid.
- Acceptance criteria are generated per user story and limited by `SPECWISE_MAX_AC_PER_STORY`.

## Retries

There is one retry layer. The LLM client is created with `max_retries=0`, and `invoke_llm_structured` in `src/nodes.py` retries up to `SPECWISE_LLM_MAX_RETRIES` times. Provider errors and invalid output are both retried and logged per attempt.

## Configuration flow

```text
Environment variable / .env
        |
        v
config/specwise.properties
        |
        v
safe defaults in src/config.py
        |
        v
AppConfig object
        |
        v
LLM provider validation
        |
        v
LLM setup + node prompt limits
```

Priority order:

1. Environment variable or `.env`
2. `config/specwise.properties`
3. Safe default inside `src/config.py`

## LLM provider model

SpecWise AI is a bring-your-own-key app. The source code can be cloned and run by users with their own provider key.

Supported provider values:

| Provider | Description |
|---|---|
| `openai` | Default OpenAI provider |
| `openai_compatible` | Any OpenAI-compatible chat gateway with a custom base URL |

Important configuration properties:

| Property | Purpose |
|---|---|
| `SPECWISE_LLM_PROVIDER` | Selects the provider mode |
| `SPECWISE_LLM_API_KEY_ENV` | Name of the environment variable containing the provider key |
| `SPECWISE_LLM_BASE_URL` | Base URL for OpenAI-compatible providers |
| `SPECWISE_MODEL` | Model name passed to the provider |

## Error handling flow

```text
App starts generation
  |
  v
validate_runtime_config()
  |
  v
LangGraph node execution
  |
  v
LLM invocation + JSON parsing
  |
  v
Custom exception if predictable failure occurs
  |
  v
Streamlit displays friendly message
  |
  v
Structured logs capture technical details
```

Custom exceptions:

- `ConfigurationError`
- `LLMInvocationError`
- `LLMResponseParseError`

## Token optimization strategy

SpecWise AI does not pass the entire graph state to every LLM node. Each node receives only the fields needed for its task.

Examples:

| Node | Input used |
|---|---|
| `role_identifier` | Feature summary, functional requirements |
| `epic_generator` | Functional requirements, identified roles |
| `acceptance_criteria_generator` | User story IDs and text |
| `test_scenario_generator` | User stories, acceptance criteria |

This reduces unnecessary context, improves observability, and keeps token usage easier to explain.

## Testing strategy

The automated tests cover deterministic logic and the full workflow with a fake LLM:

- Configuration loading and override priority
- LLM provider validation and the single retry layer
- JSON parsing and parse failure handling
- End-to-end graph runs in structured and JSON modes
- Parallel branches and isolated token usage for concurrent runs
- Markdown formatting, traceability and the quality report
- The Streamlit UI via `AppTest`

The test suite deliberately avoids live LLM calls so tests can run safely in CI without requiring a provider key.

## Deployment architecture

```text
GitHub Repository
  |
  v
GitHub Actions pytest workflow
  |
  v
Streamlit Community Cloud / hosting platform
  |
  v
Runtime provider key configured in deployment settings
  |
  v
Live SpecWise AI app
```
