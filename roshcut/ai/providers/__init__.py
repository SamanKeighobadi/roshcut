"""A single multimodal request per draft. No retries, tools or provider fallback."""

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from ...planning import EditPlan, parse_plan
from ...planning.io import decode_json
from ..evidence import Evidence
from . import chat


@dataclass(frozen=True)
class Settings:
    provider: Literal["mock", "local", "openai"] = "mock"
    model: str | None = None
    port: int = 8080
    allow_remote: bool = False
    allow_image_upload: bool = False


def _mock(evidence):
    decisions = {
        o.region.id: "blur" if o.kind == "privacy" else "skip" for o in evidence.observations
    }
    return chat.Reply(json.dumps(decisions))


def validate(evidence: Evidence, content: str) -> EditPlan:
    """Bind the untrusted choices only to regions and timing supplied by the host."""
    try:
        choices = decode_json(content.encode(), limit=4096)
        if not isinstance(choices, dict) or set(choices) != {
            o.region.id for o in evidence.observations
        }:
            raise ValueError
        actions = []
        for o in evidence.observations:
            target = o.region.id
            kind = choices[target]
            if kind not in chat.CHOICES[o.kind]:
                raise ValueError
            if kind != "skip":
                actions.append(
                    {
                        "id": f"edit_{target}",
                        "type": kind,
                        "target": target,
                        "start_frame": evidence.start,
                        "end_frame": evidence.stop,
                    }
                )
        plan = {
            "version": "1.0",
            "source": evidence.source.model_dump(),
            "regions": [o.region.model_dump() for o in evidence.observations],
            "actions": actions,
        }
        return parse_plan(json.dumps(plan))
    except (ValueError, TypeError):
        raise ValueError("Invalid provider decisions or draft plan") from None


def propose(evidence: Evidence, settings: Settings = Settings()):
    """Return a locally validated candidate and redacted usage measurements."""
    provider = settings.provider
    if provider not in ("mock", "local", "openai"):
        raise ValueError("Unknown provider")
    if provider != "openai" and (settings.allow_remote or settings.allow_image_upload):
        raise ValueError("Remote permissions only apply to OpenAI")
    if provider == "mock" and settings.model is not None:
        raise ValueError("The mock has no model option")
    model = (
        settings.model or {"mock": "mock-v1", "local": "local", "openai": "gpt-4.1-mini"}[provider]
    )
    body = chat.build_request(evidence, model, hosted=provider == "openai")
    start = perf_counter()
    if provider == "mock":
        reply = _mock(evidence)
    elif provider == "local":
        reply = chat.local(body, settings.port)
    else:
        reply = chat.openai(
            body,
            allow_remote=settings.allow_remote,
            allow_image_upload=settings.allow_image_upload,
        )
    elapsed = perf_counter() - start
    plan = validate(evidence, reply.content)
    masks = {a.target for a in plan.actions if a.type == "blur"}
    return plan, {
        "provider": provider,
        "model": model,
        "prompt_version": chat.PROMPT_VERSION,
        "request_bytes": len(body),
        "image_bytes": len(evidence.image or b""),
        "latency_ms": round(elapsed * 1000, 2),
        "input_tokens": reply.input_tokens,
        "output_tokens": reply.output_tokens,
        "api_cost_usd": None if provider == "openai" else 0,
        "unmasked_candidates": [
            o.region.id
            for o in evidence.observations
            if o.kind == "privacy" and o.region.id not in masks
        ],
        "review_required": True,
    }
