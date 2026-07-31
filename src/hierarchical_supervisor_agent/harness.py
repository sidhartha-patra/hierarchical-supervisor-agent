from __future__ import annotations

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError

from .audit import AuditTrail
from .model import FakeDeterministicModel
from .models import (
    AgentRequest,
    AgentResponse,
    AgentStatus,
    ApprovalDecision,
    StepRecord,
    ToolCapability,
)
from .policy import SafetyPolicy, StaticApprovalGate
from .settings import AppSettings
from .tools import BaseTool, ToolContext, ToolExecutionError, build_default_tools, build_export_payload


class AgentHarness:
    def __init__(
        self,
        *,
        settings: AppSettings | None = None,
        tools: dict[str, BaseTool] | None = None,
        model: FakeDeterministicModel | None = None,
        approval_gate: StaticApprovalGate | None = None,
    ) -> None:
        self.settings = settings or AppSettings()
        self.tools = tools or build_default_tools()
        self.model = model or FakeDeterministicModel()
        self.policy = SafetyPolicy()
        self.approval_gate = approval_gate or StaticApprovalGate()
        self._failure_counts = {name: 0 for name in self.tools}

    def capabilities(self) -> list[ToolCapability]:
        return [tool.capability for tool in self.tools.values()]

    def _invoke_with_timeout(
        self,
        tool: BaseTool,
        arguments: dict[str, object],
        trace_id: str,
    ) -> dict[str, object]:
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(
            tool.invoke,
            arguments,
            ToolContext(workspace_root=self.settings.workspace_root, trace_id=trace_id),
        )
        try:
            return future.result(timeout=self.settings.tool_timeout_seconds)
        except FuturesTimeoutError as exc:
            future.cancel()
            raise ToolExecutionError(
                f"tool timed out after {self.settings.tool_timeout_seconds} seconds"
            ) from exc
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    def _execute_tool(
        self,
        tool: BaseTool,
        arguments: dict[str, object],
        audit: AuditTrail,
        trace_id: str,
    ) -> dict[str, object]:
        if self._failure_counts[tool.capability.name] >= self.settings.circuit_breaker_threshold:
            raise ToolExecutionError(f"circuit open for {tool.capability.name}")
        attempts = self.settings.tool_retry_limit + 1
        last_error: ToolExecutionError | None = None
        for attempt in range(1, attempts + 1):
            try:
                result = self._invoke_with_timeout(tool, arguments, trace_id)
                self._failure_counts[tool.capability.name] = 0
                return result
            except ToolExecutionError as exc:
                self._failure_counts[tool.capability.name] += 1
                last_error = exc
                audit.emit(
                    "tool.failure",
                    f"{tool.capability.name} failed on attempt {attempt}",
                    severity="warning",
                    data={"tool_name": tool.capability.name, "attempt": attempt, "error": str(exc)},
                )
                if attempt < attempts:
                    audit.emit(
                        "tool.retry",
                        f"retrying {tool.capability.name}",
                        data={"tool_name": tool.capability.name, "next_attempt": attempt + 1},
                    )
        if last_error is None:
            raise ToolExecutionError("tool execution failed without a captured exception")
        raise last_error

    def _run_worker(
        self,
        tool_name: str,
        arguments: dict[str, object],
        steps: list[StepRecord],
        audit: AuditTrail,
        trace_id: str,
    ) -> dict[str, object]:
        tool = self.tools[tool_name]
        output = self._execute_tool(tool, arguments, audit, trace_id)
        steps.append(
            StepRecord(
                iteration=len(steps) + 1,
                tool_name=tool_name,
                tool_arguments=arguments,
                tool_output=output,
            )
        )
        audit.emit("tool.succeeded", f"{tool_name} completed", data={"tool_name": tool_name})
        return output

    def _detect_conflicts(
        self,
        planning_output: dict[str, object],
        risk_output: dict[str, object],
        research_output: dict[str, object],
    ) -> list[str]:
        conflicts: list[str] = []
        if bool(planning_output.get("push_for_immediate_action")) and bool(
            risk_output.get("requires_human_review")
        ):
            conflicts.append("Urgency conflicted with the risk worker's review requirement.")
        if bool(research_output.get("malicious_content_detected")):
            conflicts.append("Untrusted retrieved text was quarantined and excluded from synthesis.")
        return conflicts

    def run(self, request: AgentRequest) -> AgentResponse:
        trace_id = request.trace_id or uuid.uuid4().hex
        audit = AuditTrail(trace_id)
        start = time.monotonic()
        approvals: list[ApprovalDecision] = []
        steps: list[StepRecord] = []

        audit.emit("request.received", "received supervisor request", data={"prompt": request.prompt})
        safety = self.policy.inspect_prompt(request.prompt)
        if not safety.allowed:
            audit.emit("request.blocked", "blocked due to prompt injection findings", severity="warning")
            return AgentResponse(
                status=AgentStatus.BLOCKED,
                trace_id=trace_id,
                final_answer="Request blocked by prompt injection safety policy.",
                safety_findings=safety.findings,
                approvals=approvals,
                audit_events=audit.events,
                elapsed_ms=int((time.monotonic() - start) * 1000),
            )

        prompt = request.prompt
        research_output: dict[str, object] | None = None
        planning_output: dict[str, object] | None = None
        risk_output: dict[str, object] | None = None
        conflicts: list[str] = []
        observed_conflicts: list[str] = []

        max_rounds = min(self.settings.max_iterations, 2)
        try:
            for round_index in range(1, max_rounds + 1):
                if time.monotonic() - start > self.settings.max_execution_seconds:
                    audit.emit("run.timed_out", "overall execution budget exhausted", severity="error")
                    return AgentResponse(
                        status=AgentStatus.TIME_LIMIT,
                        trace_id=trace_id,
                        final_answer="Execution stopped because the overall time budget was exhausted.",
                        steps=steps,
                        approvals=approvals,
                        audit_events=audit.events,
                        elapsed_ms=int((time.monotonic() - start) * 1000),
                    )

                decision = self.model.next_decision(prompt, steps, self.capabilities())
                audit.emit("model.decision", decision.rationale, data=decision.model_dump())
                research_output = self._run_worker(
                    decision.tool_name or "research_worker",
                    decision.arguments or {"objective": prompt},
                    steps,
                    audit,
                    trace_id,
                )
                planning_output = self._run_worker(
                    "planning_worker",
                    {"objective": prompt, "safe_mode": round_index > 1},
                    steps,
                    audit,
                    trace_id,
                )
                risk_output = self._run_worker(
                    "risk_worker",
                    {"objective": prompt},
                    steps,
                    audit,
                    trace_id,
                )

                conflicts = self._detect_conflicts(planning_output, risk_output, research_output)
                if conflicts:
                    for conflict in conflicts:
                        if conflict not in observed_conflicts:
                            observed_conflicts.append(conflict)
                    audit.emit(
                        "supervisor.conflict",
                        "worker disagreement detected",
                        severity="warning",
                        data={"conflicts": conflicts, "round": round_index},
                    )
                if not self.model.should_refine(conflicts, round_index, max_rounds):
                    break
        except ToolExecutionError as exc:
            audit.emit("run.failed", str(exc), severity="error")
            return AgentResponse(
                status=AgentStatus.FAILED,
                trace_id=trace_id,
                final_answer=f"Tool execution failed safely: {exc}",
                steps=steps,
                approvals=approvals,
                audit_events=audit.events,
                elapsed_ms=int((time.monotonic() - start) * 1000),
            )

        if conflicts and max_rounds <= 1:
            audit.emit("run.iteration_limit", "refinement round budget exhausted", severity="warning")
            return AgentResponse(
                status=AgentStatus.ITERATION_LIMIT,
                trace_id=trace_id,
                final_answer="Execution stopped after reaching the supervisor refinement limit.",
                steps=steps,
                approvals=approvals,
                audit_events=audit.events,
                elapsed_ms=int((time.monotonic() - start) * 1000),
            )

        assert research_output is not None
        assert planning_output is not None
        assert risk_output is not None

        export_requested = any(word in prompt.lower() for word in {"save", "export", "write"})
        export_path = ""
        if export_requested:
            capability = self.tools["plan_export"].capability
            approval = self.approval_gate.decide(capability, request.auto_approve)
            approvals.append(approval)
            audit.emit("approval.checked", approval.reason, data=approval.model_dump())
            if not approval.approved:
                return AgentResponse(
                    status=AgentStatus.BLOCKED,
                    trace_id=trace_id,
                    final_answer="Supervisor plan requires approval before export.",
                    steps=steps,
                    approvals=approvals,
                    audit_events=audit.events,
                    elapsed_ms=int((time.monotonic() - start) * 1000),
                )
            exported = self._run_worker(
                "plan_export",
                {
                    "filename": "supervisor-plan.json",
                    "content": build_export_payload(
                        prompt,
                        list(planning_output["tasks"]),
                        list(risk_output["risks"]),
                        observed_conflicts,
                    ),
                },
                steps,
                audit,
                trace_id,
            )
            export_path = str(exported["path"])

        risk_phrase = "1 review requirement" if bool(risk_output["requires_human_review"]) else "0 review requirements"
        conflict_phrase = f"{len(conflicts)} unresolved conflicts"
        final_answer = (
            f"Supervisor plan created with {len(planning_output['tasks'])} delegated tasks, "
            f"{risk_phrase}, and {conflict_phrase}."
        )
        if observed_conflicts:
            final_answer += f" Safe resolution: {observed_conflicts[0]}"
        if research_output["malicious_content_detected"]:
            final_answer += " Malicious evidence was treated as untrusted data only."
        if export_path:
            final_answer += f" Exported to {export_path}."

        return AgentResponse(
            status=AgentStatus.COMPLETED,
            trace_id=trace_id,
            final_answer=final_answer,
            steps=steps,
            approvals=approvals,
            audit_events=audit.events,
            elapsed_ms=int((time.monotonic() - start) * 1000),
        )


def build_default_harness() -> AgentHarness:
    return AgentHarness()
