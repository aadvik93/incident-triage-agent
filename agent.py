"""
Incident Triage Agent — instrumented with OpenTelemetry for SigNoz.

This agent simulates an on-call assistant:
  1. Plans an investigation (LLM call)
  2. Searches logs (mock tool)
  3. Searches a runbook (mock tool)
  4. Scores severity (mock tool)
  5. Summarizes a recommended action (LLM call)

Every step is wrapped in an OpenTelemetry span with useful attributes
(tokens, cost, latency) so the full run shows up as one connected trace
in SigNoz, alongside metrics you can dashboard and alert on.
"""

import os
import time

from dotenv import load_dotenv
load_dotenv()

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource

from google import genai

# ---------------- OpenTelemetry setup ----------------
OTEL_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")

resource = Resource(attributes={"service.name": "incident-triage-agent"})
provider = TracerProvider(resource=resource)
otlp_exporter = OTLPSpanExporter(endpoint=OTEL_ENDPOINT, insecure=True)
provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("incident-triage-agent")

# ---------------- LLM client (Google Gemini — free tier, no card needed) ----------------
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

INPUT_COST_PER_TOKEN = 0.0
OUTPUT_COST_PER_TOKEN = 0.0


def tool_log_search(incident_desc):
    with tracer.start_as_current_span("agent.tool.log_search") as span:
        time.sleep(0.3)
        span.set_attribute("tool.name", "log_search")
        logs = [
            "ERROR: Connection timeout to payment-service",
            "WARN: Retry attempt 3/3 failed",
            "ERROR: Circuit breaker opened for payment-service",
        ]
        span.set_attribute("tool.result_count", len(logs))
        return logs


def tool_runbook_search(incident_desc):
    with tracer.start_as_current_span("agent.tool.runbook_search") as span:
        time.sleep(0.2)
        span.set_attribute("tool.name", "runbook_search")
        runbook = (
            "Runbook: Payment Service Timeout -> Check downstream DB "
            "connection pool, restart pod if pool exhausted."
        )
        span.set_attribute("tool.result_found", True)
        return runbook


def tool_severity_scorer(logs):
    with tracer.start_as_current_span("agent.tool.severity_scorer") as span:
        time.sleep(0.1)
        error_count = sum(1 for l in logs if "ERROR" in l)
        severity = "HIGH" if error_count >= 2 else "MEDIUM" if error_count == 1 else "LOW"
        span.set_attribute("tool.name", "severity_scorer")
        span.set_attribute("severity.level", severity)
        span.set_attribute("severity.error_count", error_count)
        return severity


def llm_plan(incident_desc):
    with tracer.start_as_current_span("agent.llm.plan") as span:
        span.set_attribute("llm.model", MODEL)
        start = time.time()
        prompt = (
            f"An incident was reported: '{incident_desc}'. "
            "In 2-3 sentences, outline a plan to investigate it "
            "(what to check first, second, third)."
        )
        response = client.models.generate_content(model=MODEL, contents=prompt)
        latency = time.time() - start
        text = response.text
        _record_llm_attrs(span, response, latency)
        return text


def llm_summarize(incident_desc, logs, runbook, severity, plan):
    with tracer.start_as_current_span("agent.llm.summarize") as span:
        span.set_attribute("llm.model", MODEL)
        start = time.time()
        prompt = (
            f"Incident: {incident_desc}\n"
            f"Severity: {severity}\n"
            f"Logs found: {logs}\n"
            f"Relevant runbook: {runbook}\n"
            f"Investigation plan: {plan}\n\n"
            "Write a final 3-4 sentence recommended action for the on-call engineer."
        )
        response = client.models.generate_content(model=MODEL, contents=prompt)
        latency = time.time() - start
        text = response.text
        _record_llm_attrs(span, response, latency)

        mentions_unknown_service = "payment-service" not in text and "service" in text.lower()
        span.set_attribute("hallucination.flag", bool(mentions_unknown_service))
        return text


def _record_llm_attrs(span, response, latency):
    usage = response.usage_metadata
    input_tokens = usage.prompt_token_count
    output_tokens = usage.candidates_token_count
    span.set_attribute("llm.input_tokens", input_tokens)
    span.set_attribute("llm.output_tokens", output_tokens)
    span.set_attribute("llm.latency_seconds", round(latency, 3))
    cost = input_tokens * INPUT_COST_PER_TOKEN + output_tokens * OUTPUT_COST_PER_TOKEN
    span.set_attribute("llm.estimated_cost_usd", round(cost, 6))


def run_incident_triage(incident_desc):
    with tracer.start_as_current_span("agent.run") as run_span:
        run_span.set_attribute("incident.description", incident_desc)
        print(f"\n🚨 Incident: {incident_desc}\n")

        plan = llm_plan(incident_desc)
        print(f"📋 Plan:\n{plan}\n")

        logs = tool_log_search(incident_desc)
        print("📜 Logs found:\n" + "\n".join(logs) + "\n")

        runbook = tool_runbook_search(incident_desc)
        print(f"📖 Runbook:\n{runbook}\n")

        severity = tool_severity_scorer(logs)
        print(f"⚠️  Severity: {severity}\n")

        summary = llm_summarize(incident_desc, logs, runbook, severity, plan)
        print(f"✅ Recommended Action:\n{summary}\n")

        run_span.set_attribute("severity.final", severity)

    provider.shutdown()
    print("✔ Trace sent to SigNoz — check http://localhost:8080\n")


if __name__ == "__main__":
    default_incident = "Payment service returning 500 errors intermittently for the last 20 minutes"
    incident = input(f"Describe the incident [{default_incident}]: ").strip() or default_incident
    run_incident_triage(incident)
