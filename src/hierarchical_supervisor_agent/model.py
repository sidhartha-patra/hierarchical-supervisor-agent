from __future__ import annotations

from collections.abc import Iterable

from .models import ModelDecision, StepRecord, ToolCapability


class FakeDeterministicModel:
    def next_decision(
        self,
        prompt: str,
        steps: list[StepRecord],
        capabilities: Iterable[ToolCapability],
    ) -> ModelDecision:
        if not steps:
            return ModelDecision(
                kind="tool",
                rationale="start with research worker",
                tool_name="research_worker",
                arguments={"objective": prompt},
            )
        tool_names = [step.tool_name for step in steps]
        if tool_names[-1] == "research_worker":
            return ModelDecision(
                kind="tool",
                rationale="grounding gathered; build delegated tasks",
                tool_name="planning_worker",
                arguments={"objective": prompt, "safe_mode": False},
            )
        if tool_names[-1] == "planning_worker" and "risk_worker" not in tool_names:
            return ModelDecision(
                kind="tool",
                rationale="planning complete; assess safety and approvals",
                tool_name="risk_worker",
                arguments={"objective": prompt},
            )
        if tool_names[-1] == "risk_worker":
            return ModelDecision(
                kind="final",
                rationale="all specialist inputs collected",
                final_answer="workers complete",
            )
        return ModelDecision(
            kind="final",
            rationale="no further worker action required",
            final_answer="workers complete",
        )

    def should_refine(self, conflicts: list[str], rounds_run: int, max_rounds: int) -> bool:
        return bool(conflicts) and rounds_run < max_rounds
