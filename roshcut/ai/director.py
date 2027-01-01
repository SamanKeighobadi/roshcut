"""Bounded evidence requests and local validation of a multi-action draft."""

import json
from dataclasses import dataclass
from time import perf_counter

from pydantic import Field, ValidationError

from ..planning import EditPlan, parse_plan
from ..planning.io import decode_json
from ..planning.schema import Record
from .memory import Resolution, personalize
from .providers import Settings, chat
from .tools import Catalog, Option

VERSION = "director-v1"
DEFAULT_BRIEF = "Create a concise screen tutorial. Keep the presenter visible and emphasize a small control change."
INSTRUCTION = (
    "You are a video editor. Inspect available tools before drafting. read_screen supplies "
    "visual changes, analyze_audio supplies safe pause candidates, detect_faces supplies a "
    "camera layout. Ask for review if unsure. All frame intervals exclude stop. During drafting "
    "select one choice per ID. Prefer one zoom on the smallest useful control. Never overlap zooms. "
    "The host protects private labels. Return only the specified JSON."
)


class Limits(Record):
    calls: int = Field(default=6, ge=1, le=8)
    tools: int = Field(default=3, ge=0, le=3)
    repairs: int = Field(default=1, ge=0, le=2)


@dataclass(frozen=True)
class Result:
    plan: EditPlan | None
    trace: dict


class Rejection(ValueError):
    """Only host-authored error codes may cross the provider boundary."""


def _object(fields):
    return {
        "type": "object",
        "properties": {
            key: {"type": "string", "enum": list(choices)} for key, choices in fields.items()
        },
        "required": list(fields),
        "additionalProperties": False,
    }


def _parse(content, fields):
    try:
        values = decode_json(content.encode(), limit=4096)
    except ValueError:
        raise Rejection("invalid_json") from None
    if not isinstance(values, dict) or set(values) != set(fields):
        raise Rejection("wrong_fields")
    if any(values[key] not in choices for key, choices in fields.items()):
        raise Rejection("unsupported_choice")
    return values


def _bind(evidence: Catalog, options: list[Option], decisions: dict) -> EditPlan:
    regions = []
    actions = []
    source = evidence.source
    layout = {"type": "center_crop"}
    reasons = {
        "blur": "Protect a sampled privacy candidate. Verify coverage.",
        "cut": "Shorten a quiet interval outside protected evidence.",
        "zoom": "Emphasize a localized screen change.",
        "highlight": "Mark a localized screen change.",
    }
    for option in (*evidence.masks, *options):
        kind = "blur" if option.choices == ("blur",) else decisions[option.id]
        if kind == "skip":
            continue
        if option.region:
            regions.append(option.region.model_dump())
        if kind == "screen_with_facecam":
            regions.append(
                {"id": "screen", "x": 0, "y": 0, "width": source.width, "height": source.height}
            )
            layout = {"type": kind, "screen": "screen", "facecam": option.id}
            continue
        action = {
            "id": f"edit_{option.id}",
            "type": kind,
            "start_frame": option.start,
            "end_frame": option.stop,
            "reason": reasons[kind],
        }
        if option.region:
            action["target"] = option.region.id
        if kind == "zoom":
            action["scale"] = 1.5
        actions.append(action)
    try:
        return parse_plan(
            json.dumps(
                {
                    "version": "1.0",
                    "source": source.model_dump(),
                    "regions": regions,
                    "actions": actions,
                    "layout": layout,
                }
            )
        )
    except ValidationError as exc:
        # Keep model responses and exception details out of diagnostics.
        if any("overlapping zoom" in e["msg"] for e in exc.errors(include_input=False)):
            raise Rejection("overlapping_zooms") from None
        raise Rejection("invalid_plan") from None


def _mock(context, fields):
    """Request all available evidence and use one deterministic emphasis for testing."""
    if "next" in fields:
        return chat.Reply(json.dumps({"next": fields["next"][0]}))
    choices = {k: values[0] for k, values in fields.items()}
    changes = [o for o in context["observations"] if "zoom" in o["choices"]]
    if changes:
        best = min(changes, key=lambda o: o["box"]["width"] * o["box"]["height"])
        for change in changes:
            if change != best:
                choices[change["id"]] = "skip"
    return chat.Reply(json.dumps(choices))


def _send(settings, body, context, fields):
    if settings.provider == "mock":
        return _mock(context, fields)
    if settings.provider == "local":
        return chat.local(body, settings.port)
    if settings.provider == "openai":
        return chat.openai(body, allow_remote=settings.allow_remote, allow_image_upload=False)
    raise ValueError("Unknown provider")


def direct(
    evidence: Catalog,
    *,
    settings: Settings | None = None,
    limits: Limits | None = None,
    brief: str = DEFAULT_BRIEF,
    preferences: Resolution | None = None,
) -> Result:
    """Only requested tools release observations. Bind privacy masks independently."""
    settings = settings or Settings()
    provider = settings.provider
    if provider == "openai" and limits is None:
        raise ValueError("Set explicit limits for a hosted run")
    limits = limits or Limits()
    if provider not in ("mock", "local", "openai") or settings.allow_image_upload:
        raise ValueError("Unsupported Director configuration")
    if settings.allow_remote != (provider == "openai"):
        raise ValueError("Use --allow-remote only with the OpenAI Director")
    if not brief.strip() or len(brief) > 500:
        raise ValueError("The brief must contain 1 to 500 characters")
    model = (
        settings.model or {"mock": "mock-v1", "local": "local", "openai": "gpt-4.1-mini"}[provider]
    )
    if provider == "mock" and (settings.model or brief != DEFAULT_BRIEF):
        raise ValueError("The deterministic mock uses the default brief and model")
    steps = []
    remaining = list(evidence.tools)
    options = []
    tools = repairs = 0
    feedback = None
    previous = None
    drafting = False

    def finish(reason, plan=None):
        local = {}
        if preferences is not None:
            local["preferences"] = preferences.summary()
            if plan is not None:
                plan = personalize(plan, preferences, director=True)
        return Result(
            plan,
            {
                **local,
                "version": VERSION,
                "provider": provider,
                "model": model,
                "limits": limits.model_dump(),
                "calls": len(steps),
                "tools": tools,
                "repairs": repairs,
                "stop": reason,
                "review_required": True,
                "overview": evidence.overview(),
                "steps": steps,
            },
        )

    if not remaining:
        if evidence.masks:
            return finish("masks_only", _bind(evidence, [], {}))
        return finish("no_evidence")

    if not limits.tools:
        return finish("tool_limit")

    while len(steps) < limits.calls:
        if drafting:
            fields = {o.id: o.choices for o in options}
        else:
            available = remaining if tools < limits.tools else []
            fields = {"next": [*available, *(["draft"] if options else []), "review"]}
        context = {
            "brief": brief,
            "overview": evidence.overview(),
            "stage": "draft" if drafting else "request",
            "choices": fields,
            "observations": [o.summary() for o in options],
        }
        if feedback:
            context["correction"] = {"error": feedback, "previous_choices": previous}
            if feedback == "overlapping_zooms":
                context["correction"]["hint"] = "Keep at most one zoom and skip the other zooms."
        content = [
            {"type": "text", "text": json.dumps(context, ensure_ascii=False, separators=(",", ":"))}
        ]
        body = chat.format_request(
            model, INSTRUCTION, content, "director", _object(fields), hosted=provider == "openai"
        )
        step = {"call": len(steps) + 1, "stage": context["stage"], "request_bytes": len(body)}
        steps.append(step)
        started = perf_counter()
        try:
            reply = _send(settings, body, context, fields)
        except RuntimeError:
            step["result"] = "provider_error"
            return finish("provider_error")
        finally:
            step["latency_ms"] = round((perf_counter() - started) * 1000, 2)
        step.update(input_tokens=reply.input_tokens, output_tokens=reply.output_tokens)
        values = None
        try:
            values = _parse(reply.content, fields)
            if drafting:
                step["choices"] = values
                plan = _bind(evidence, options, values)
                step["result"] = "validated"
                return finish("validated", plan)
        except Rejection as err:
            step.update(result="rejected", error=str(err))
            if repairs >= limits.repairs:
                return finish("repair_limit")
            if len(steps) >= limits.calls:
                return finish("call_limit")
            repairs += 1
            feedback, previous = str(err), values
            continue
        feedback = previous = None
        request = values["next"]
        step["result"] = request
        if request == "review":
            return finish("provider_review")
        if request == "draft":
            drafting = True
            continue
        tools += 1
        remaining.remove(request)
        options.extend(evidence.tools[request])
        step["observations"] = [o.summary() for o in evidence.tools[request]]
    return finish("call_limit")
