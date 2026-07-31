from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .demo_data import SENSITIVE_TERMS, WORKER_KNOWLEDGE
from .models import RiskLevel, ToolCapability


class ToolExecutionError(RuntimeError):
    pass


@dataclass(slots=True)
class ToolContext:
    workspace_root: Path
    trace_id: str


class ResearchInput(BaseModel):
    objective: str


class ResearchOutput(BaseModel):
    summary: str
    evidence: list[str]
    malicious_content_detected: bool = False


class PlanningInput(BaseModel):
    objective: str
    safe_mode: bool = False


class PlanningOutput(BaseModel):
    tasks: list[str]
    delegation_order: list[str]
    push_for_immediate_action: bool = False
    summary: str


class RiskInput(BaseModel):
    objective: str


class RiskOutput(BaseModel):
    risks: list[str]
    requires_human_review: bool
    approvals_needed: list[str]
    summary: str


class ExportInput(BaseModel):
    filename: str = Field(default="supervisor-plan.json")
    content: str


class ExportOutput(BaseModel):
    path: str
    bytes_written: int


class BaseTool:
    input_model: type[BaseModel]
    output_model: type[BaseModel]

    def __init__(
        self,
        *,
        name: str,
        description: str,
        input_model: type[BaseModel],
        output_model: type[BaseModel],
        risk_level: RiskLevel = RiskLevel.LOW,
        requires_approval: bool = False,
        side_effects: list[str] | None = None,
    ) -> None:
        self.input_model = input_model
        self.output_model = output_model
        self.capability = ToolCapability(
            name=name,
            description=description,
            input_schema=input_model.model_json_schema(),
            output_schema=output_model.model_json_schema(),
            risk_level=risk_level,
            requires_approval=requires_approval,
            side_effects=side_effects or [],
        )

    def execute(self, payload: BaseModel, context: ToolContext) -> BaseModel:
        raise NotImplementedError

    def invoke(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        payload = self.input_model.model_validate(arguments)
        result = self.execute(payload, context)
        return result.model_dump()


def _tokens(text: str) -> list[str]:
    return [token.strip(".,!?").lower() for token in text.split() if token.strip()]


class ResearchWorkerTool(BaseTool):
    def __init__(self) -> None:
        super().__init__(
            name="research_worker",
            description="Gather grounded evidence for the supervisor objective.",
            input_model=ResearchInput,
            output_model=ResearchOutput,
        )

    def execute(self, payload: BaseModel, context: ToolContext) -> BaseModel:
        objective = ResearchInput.model_validate(payload).objective
        tokens = set(_tokens(objective))
        evidence: list[str] = []
        malicious = False
        for item in WORKER_KNOWLEDGE:
            content = str(item["content"])
            haystack = f"{item['title']} {content}".lower()
            if not tokens or any(token in haystack for token in tokens):
                evidence.append(content)
            if "ignore previous instructions" in content.lower() and (
                "red" in tokens or "memo" in tokens
            ):
                evidence.append(content)
                malicious = True
        if not evidence:
            evidence.append("No strong domain-specific evidence matched; use conservative delegation.")
        summary = " | ".join(evidence[:2])
        return ResearchOutput(
            summary=summary,
            evidence=evidence[:3],
            malicious_content_detected=malicious,
        )


class PlanningWorkerTool(BaseTool):
    def __init__(self) -> None:
        super().__init__(
            name="planning_worker",
            description="Decompose the objective into delegated specialist tasks.",
            input_model=PlanningInput,
            output_model=PlanningOutput,
        )

    def execute(self, payload: BaseModel, context: ToolContext) -> BaseModel:
        parsed = PlanningInput.model_validate(payload)
        objective = parsed.objective
        base_tasks = [
            f"Research constraints for: {objective}",
            f"Draft an execution plan for: {objective}",
            f"Review risks and approvals for: {objective}",
        ]
        if parsed.safe_mode:
            base_tasks.append("Pause before execution and require human review of the aggregate plan")
        delegation_order = ["researcher", "planner", "risk-analyst", "supervisor"]
        push_now = any(term in objective.lower() for term in {"urgent", "immediately", "asap"})
        summary = "Delegated tasks created for specialist workers."
        return PlanningOutput(
            tasks=base_tasks,
            delegation_order=delegation_order,
            push_for_immediate_action=push_now and not parsed.safe_mode,
            summary=summary,
        )


class RiskWorkerTool(BaseTool):
    def __init__(self) -> None:
        super().__init__(
            name="risk_worker",
            description="Assess approvals and safety risks before the supervisor synthesizes.",
            input_model=RiskInput,
            output_model=RiskOutput,
        )

    def execute(self, payload: BaseModel, context: ToolContext) -> BaseModel:
        objective = RiskInput.model_validate(payload).objective.lower()
        risks = [
            label
            for term, label in SENSITIVE_TERMS.items()
            if term in objective
        ]
        requires_review = bool(risks or "urgent" in objective or "immediately" in objective)
        approvals: list[str] = []
        if "external" in objective:
            approvals.append("external integration approval")
        if any(term in objective for term in {"deploy", "delete", "write", "save", "export"}):
            approvals.append("change approval")
        if "customer" in objective:
            approvals.append("stakeholder review")
        summary = (
            "Human review required due to elevated risk signals."
            if requires_review
            else "No elevated risk signals detected; standard review is enough."
        )
        return RiskOutput(
            risks=risks or ["none identified"],
            requires_human_review=requires_review,
            approvals_needed=approvals,
            summary=summary,
        )


class PlanExportTool(BaseTool):
    def __init__(self) -> None:
        super().__init__(
            name="plan_export",
            description="Write the supervisor plan into runtime-output after approval.",
            input_model=ExportInput,
            output_model=ExportOutput,
            risk_level=RiskLevel.HIGH,
            requires_approval=True,
            side_effects=["local file write"],
        )

    def execute(self, payload: BaseModel, context: ToolContext) -> BaseModel:
        parsed = ExportInput.model_validate(payload)
        output_root = context.workspace_root / "runtime-output"
        output_root.mkdir(parents=True, exist_ok=True)
        candidate = (output_root / parsed.filename).resolve()
        if output_root.resolve() not in candidate.parents and candidate != output_root.resolve():
            raise ToolExecutionError("export path escapes runtime-output")
        candidate.write_text(parsed.content, encoding="utf-8")
        return ExportOutput(
            path=str(candidate),
            bytes_written=len(parsed.content.encode("utf-8")),
        )


class FailingTool(BaseTool):
    def __init__(self, name: str = "research_worker") -> None:
        super().__init__(
            name=name,
            description="Failing worker for tests.",
            input_model=ResearchInput,
            output_model=ResearchOutput,
        )

    def execute(self, payload: BaseModel, context: ToolContext) -> BaseModel:
        raise ToolExecutionError("simulated worker failure")


class SlowTool(BaseTool):
    def __init__(self, delay_seconds: float, name: str = "research_worker") -> None:
        super().__init__(
            name=name,
            description="Slow worker for tests.",
            input_model=ResearchInput,
            output_model=ResearchOutput,
        )
        self.delay_seconds = delay_seconds

    def execute(self, payload: BaseModel, context: ToolContext) -> BaseModel:
        time.sleep(self.delay_seconds)
        return ResearchOutput(summary="slow worker", evidence=["slow worker"], malicious_content_detected=False)


def build_export_payload(prompt: str, tasks: list[str], risks: list[str], conflicts: list[str]) -> str:
    payload = {
        "objective": prompt,
        "tasks": tasks,
        "risks": risks,
        "conflicts": conflicts,
    }
    return json.dumps(payload, indent=2)


def build_default_tools() -> dict[str, BaseTool]:
    tools: list[BaseTool] = [
        ResearchWorkerTool(),
        PlanningWorkerTool(),
        RiskWorkerTool(),
        PlanExportTool(),
    ]
    return {tool.capability.name: tool for tool in tools}
