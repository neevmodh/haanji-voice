"""Who understands a sentence the rules could not read: our own model, then up to two hosted models, in that order.

Each one either proposes an intent or says nothing. The first proposal wins; when all are silent the engine asks the
caller. Nothing here decides anything: the engine checks the proposal, and the Policy Gate checks the action."""
from __future__ import annotations

import os
import time

from .llm_nlu import MIN_CONFIDENCE, Context, LlmUnderstanding, Understanding
from .nlu import Parse
from .samajh import load as load_samajh

NEXT_BY_S = 0.9         # a further model is only asked if the caller has waited less than this


class FallbackChain:
    def __init__(self, steps: list):
        self.steps = steps
        self.last_tokens: int | None = None
        self.model = "+".join(s.model for s in steps)

    @property
    def enabled(self) -> bool:
        return bool(self.steps)

    def __call__(self, text: str) -> Parse | None:
        u = self.understand(text, None)
        return u.parse if u else None

    def understand(self, text: str, ctx: Context | None = None) -> Understanding | None:
        t0, unsure = time.perf_counter(), None
        self.last_tokens = None
        for step in self.steps:
            if time.perf_counter() - t0 > NEXT_BY_S:
                break
            try:
                u = step.understand(text, ctx)
            except Exception:  # noqa: BLE001 - one broken provider must not stop the next
                u = None
            if u is None:
                continue
            self.last_tokens = getattr(step, "last_tokens", None)
            if u.confidence >= MIN_CONFIDENCE:
                return u
            unsure = unsure or u
        return unsure

    def second_voice(self, text: str, ctx: Context | None, first: str) -> str | None:
        """What another hosted model than `first` takes the sentence for: "" when it cannot say, None when there is no other."""
        others = [s for s in self.steps if isinstance(s, LlmUnderstanding) and s.model != first]
        if not others or not first:
            return None
        try:
            u = others[0].understand(text, ctx)
        except Exception:  # noqa: BLE001 - a broken provider has no vote
            u = None
        return u.parse.intent if u and u.confidence >= MIN_CONFIDENCE else ""


def build() -> FallbackChain | None:
    """HAANJI_SAMAJH=1 adds our own model; HAANJI_NLU=hybrid or ai adds LLM_* and, when set, LLM2_*."""
    steps = [m for m in [load_samajh()] if m]
    if os.environ.get("HAANJI_NLU", "rules") in ("hybrid", "ai"):
        steps += [m for m in (LlmUnderstanding(), LlmUnderstanding(prefix="LLM2")) if m.enabled]
    return FallbackChain(steps) if steps else None
