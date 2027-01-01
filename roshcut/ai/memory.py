"""Opt-in local preferences. Only typed display and pacing settings can persist."""

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field

from ..planning.io import decode_json
from ..planning.schema import Record, Style, StyledEditPlan, style_for

Template = Literal["custom", "tutorial", "talking_head"]


class Preferences(Style):
    camera_shape: Literal["circle", "rectangle"] = "circle"
    captions: Literal["word", "plain", "off"] = "word"
    clean_audio: bool = True
    zoom_scale: float = Field(default=1.5, gt=1, le=4)
    pacing: Literal["standard", "gentle", "keep"] = "standard"


# Only explicitly populated fields participate in a merge.
TEMPLATES = {
    "custom": Preferences(),
    "tutorial": Preferences(
        zoom_scale=1.8, zoom_ramp_frames=8, camera_shape="circle", captions="word"
    ),
    "talking_head": Preferences(
        zoom_scale=1.2, zoom_ramp_frames=10, pacing="gentle", captions="plain"
    ),
}


class Profile(Record):
    version: Literal["1.0"]
    template: Template
    settings: Preferences


@dataclass(frozen=True)
class Resolution:
    values: Preferences
    origins: dict[str, str]
    template: str

    def summary(self):
        return {
            "template": self.template,
            "values": self.values.model_dump(exclude_unset=True),
            "origins": self.origins,
        }


def resolve(profile=None, template=None, overrides=None):
    template = template or (profile.template if profile else "custom")
    values, origins = {}, {}
    layers = [("template", TEMPLATES[template])]
    if profile:
        layers.append(("profile", profile.settings))
    if overrides:
        layers.append(("job", overrides))
    for origin, layer in layers:
        for key, value in layer.model_dump(exclude_unset=True).items():
            values[key] = value
            origins[key] = origin
    return Resolution(Preferences.model_validate(values), origins, template)


def personalize(plan, resolved, *, director=False):
    """Apply display choices. Only a fresh Director draft may relax pause trimming."""
    values = resolved.values.model_dump(exclude_unset=True)
    data = plan.model_dump(mode="json")
    style = style_for(plan).model_dump()
    for key in style:
        if key in values:
            style[key] = values[key]
    data.update(version="1.1", style=style)
    if "camera_shape" in values and plan.layout.type == "screen_with_facecam":
        data["layout"]["shape"] = values["camera_shape"]
    for field in ("clean_audio", "captions"):
        if field in values:
            data["output"][field] = values[field]
    if data["output"]["captions"] == "off" and any(a.type == "caption" for a in plan.actions):
        raise ValueError("An explicit caption requires captions to stay enabled")
    actions = []
    for action in data["actions"]:
        if action["type"] == "zoom" and "zoom_scale" in values:
            action["scale"] = values["zoom_scale"]
        if director and action["type"] == "cut":
            if values.get("pacing") == "keep":
                continue
            if values.get("pacing") == "gentle":
                # Keep another 100 ms of speech context at each side of a quiet gap.
                action["start_frame"] += 3
                action["end_frame"] -= 3
                if action["end_frame"] - action["start_frame"] < 6:
                    continue
        actions.append(action)
    data["actions"] = actions
    result = StyledEditPlan.model_validate(data)
    if result.regions != plan.regions or protected(result) != protected(plan):
        raise ValueError("A profile cannot change protected edits")
    return result


def protected(plan):
    return tuple(a for a in plan.actions if a.type in ("blur", "mute"))


def corrections(before, after):
    """Extract portable settings from an explicit pair of revisions, never media details."""
    if before.source != after.source:
        raise ValueError("Both revisions must describe the same source")

    def portable(plan):
        values = style_for(plan).model_dump()
        values.update(captions=plan.output.captions, clean_audio=plan.output.clean_audio)
        if plan.layout.type == "screen_with_facecam":
            values["camera_shape"] = plan.layout.shape
        return values

    old, new = portable(before), portable(after)
    changes = {k: v for k, v in new.items() if k in old and old[k] != v}
    left = {a.id: a.scale for a in before.actions if a.type == "zoom"}
    right = {a.id: a.scale for a in after.actions if a.type == "zoom"}
    if left.keys() == right.keys() and left != right and len(set(right.values())) == 1:
        changes["zoom_scale"] = next(iter(right.values()))
    return Preferences.model_validate(changes)


def check_name(path):
    if not path.name.endswith(".profile.json") or path.is_symlink():
        raise ValueError("Use a regular *.profile.json file")


def load_profile(path):
    check_name(path)
    if not path.is_file():
        raise ValueError("Profile file not found")
    with path.open("rb") as stream:
        raw = stream.read(16385)
    try:
        return Profile.model_validate(decode_json(raw, limit=16384))
    except ValueError:
        raise ValueError("Invalid profile. Check version, template and settings") from None


def write_private(path, model, *, replace=False):
    """Publish a complete file with owner-only permissions and exclusive creation."""
    if isinstance(model, Profile):
        check_name(path)
    elif replace or not path.name.endswith(".plan.json"):
        raise ValueError("Choose a new *.plan.json output")
    text = model.model_dump_json(indent=2, exclude_unset=isinstance(model, Profile)) + "\n"
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".roshcut-") as tmp:
        stage = Path(tmp) / "data"
        stage.write_text(text, encoding="utf-8")
        stage.chmod(0o600)
        if replace:
            os.replace(stage, path)
        else:
            os.link(stage, path)
