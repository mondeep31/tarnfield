"""The running account of who did what, passed on as each step finishes so the run can be watched live."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

from .contract import Step

OnStep = Callable[[Step], Awaitable[None]]


@dataclass
class StepLog:
    on_step: OnStep | None = None
    steps: list[Step] = field(default_factory=list)

    async def add(self, actor: Literal["Code", "Model", "Agent"], text: str, detail: str = "", outcome: Literal["done", "flag", "stop"] = "done") -> None:
        step = Step(at=datetime.now(timezone.utc).isoformat(timespec="milliseconds"), actor=actor, text=text, detail=detail, outcome=outcome)
        self.steps.append(step)
        if self.on_step:
            await self.on_step(step)
