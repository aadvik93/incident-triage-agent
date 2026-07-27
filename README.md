# Incident Triage Agent — Observability with SigNoz

An AI agent that investigates production incidents end-to-end — planning an
investigation, searching logs, checking a runbook, scoring severity, and
recommending an action — fully instrumented with OpenTelemetry so every step
is traced, dashboarded, and alertable in SigNoz.

**Track:** AI & Agent Observability

## The problem

AI agents chain LLM calls and tool calls together, but when something's slow,
expensive, or wrong, it's a black box. This project makes an agent's entire
decision process fully observable: every LLM call, every tool call, its
latency, token usage, and outcome — all visible as one connected trace.

## Architecture

```
Incident description
      │
      ▼
 [LLM: plan]  ──────────────► OTel span: agent.llm.plan
      │                        (tokens, latency, cost)
      ▼
 [Tool: log search] ────────► OTel span: agent.tool.log_search
      │
      ▼
 [Tool: runbook search] ────► OTel span: agent.tool.runbook_search
      │
      ▼
 [Tool: severity scorer] ───► OTel span: agent.tool.severity_scorer
      │
      ▼
 [LLM: summarize] ──────────► OTel span: agent.llm.summarize
      │                        (tokens, latency, cost, hallucination flag)
      ▼
 All spans exported via OTLP → SigNoz (traces, dashboards, alerts)
```

Every span carries custom attributes — token counts, latency, estimated cost,
severity level, and a simple hallucination heuristic — so SigNoz's query
builder can slice the data any way you like.

## What's in SigNoz

- **Traces** — every agent run is one connected trace with 6 nested spans
- **Dashboard — "Latency by Step"** — average duration per span, showing
  that the two LLM calls dominate total runtime versus the near-instant
  tool calls
- **Dashboard — "Severity Distribution"** — count of incidents grouped by
  the severity the agent assigned
- **Alert — "Slow LLM Planning Step"** — fires if the planning LLM call
  takes longer than 15 seconds

## Tech stack

- Python
- Google Gemini API (`gemini-3.5-flash`) for the LLM calls
- OpenTelemetry SDK, exported via OTLP/gRPC
- SigNoz (self-hosted via Foundry) as the observability backend

## Setup

1. **Self-host SigNoz:**
   ```bash
   curl -fsSL https://signoz.io/foundry.sh | bash
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
   cat > casting.yaml << 'EOF'
   apiVersion: v1alpha1
   kind: Installation
   metadata:
     name: signoz
   spec:
     deployment:
       flavor: compose
       mode: docker
   EOF
   foundryctl cast -f casting.yaml
   ```
   Open http://localhost:8080 once it finishes.

2. **Get a free Gemini API key** at https://ai.google.dev (no card required).

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure:**
   ```bash
   cp .env.example .env
   # then edit .env and paste your GEMINI_API_KEY
   ```

5. **Run:**
   ```bash
   python3 agent.py
   ```
   Describe an incident (or press Enter for the default example) and watch
   it plan, investigate, and recommend an action — then check
   http://localhost:8080 to see the trace.

## Demo

See the attached demo video — it shows a live run, the resulting trace
(flame graph with all 6 spans and their attributes), and the dashboard.

## AI assistance disclosure

Per hackathon rule #7, this project was built with the help of Claude
(Anthropic's AI assistant) — for writing and debugging code, troubleshooting
the SigNoz/Foundry setup, and drafting this README and the accompanying
blog post. All architecture decisions, testing, and final review were done
by me.

## Judging criteria — how this project addresses them

- **Best use of SigNoz:** traces, dashboards, and alerts all built on custom
  span attributes (tokens, cost, severity, hallucination flag), not just
  default instrumentation
- **Technical excellence:** clean separation between LLM calls and tool
  calls, each independently traced and measurable
- **Potential impact:** this pattern generalizes to any LLM agent — the same
  approach works for RAG pipelines, multi-step tool-calling agents, or
  autonomous workflows
