"""Provider-independent Edit Plans 1.0 and 1.1. All intervals use the original 30 fps clock."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..timeline import FPS

Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Text = Annotated[str, Field(min_length=1, max_length=240, pattern=r"\S")]
Positive = Annotated[int, Field(gt=0, le=2**31 - 1)]
NonNegative = Annotated[int, Field(ge=0, le=2**31 - 1)]
MAX_ACTIONS = 1000


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, frozen=True)


class Source(Record):
    """Dimensions after orientation and frame count after normalization."""

    id: Identifier
    width: Positive
    height: Positive
    frames: Positive
    fps: Literal[30]


class Output(Record):
    width: Literal[540, 720, 1080] = 1080
    height: Literal[960, 1280, 1920] = 1920
    fps: Literal[30] = FPS
    captions: Literal["word", "plain", "off"] = "word"
    clean_audio: bool = True

    @model_validator(mode="after")
    def check_ratio(self):
        if self.width * 16 != self.height * 9:
            raise ValueError("output must be 9:16")
        return self


class Region(Record):
    """Static rectangle in original, oriented source pixels, from the top left."""

    id: Identifier
    x: NonNegative
    y: NonNegative
    width: Positive
    height: Positive


class CenterCrop(Record):
    type: Literal["center_crop"]


class ScreenWithFacecam(Record):
    type: Literal["screen_with_facecam"]
    screen: Identifier
    facecam: Identifier
    shape: Literal["circle", "rectangle"] = "circle"


Layout = Annotated[CenterCrop | ScreenWithFacecam, Field(discriminator="type")]


class Interval(Record):
    id: Identifier
    start_frame: NonNegative
    end_frame: Positive
    reason: Text | None = None

    @model_validator(mode="after")
    def check_order(self):
        if self.start_frame >= self.end_frame:
            raise ValueError("start_frame must precede end_frame")
        return self


class Cut(Interval):
    """Remove this interval from picture and sound."""

    type: Literal["cut"]


class Zoom(Interval):
    type: Literal["zoom"]
    target: Identifier
    scale: float = Field(gt=1, le=4)


class Blur(Interval):
    """Mask a source region before all crops, zooms and copies."""

    type: Literal["blur"]
    target: Identifier
    radius_px: int = Field(default=12, ge=1, le=128)


class Highlight(Interval):
    type: Literal["highlight"]
    target: Identifier


class Title(Interval):
    type: Literal["title"]
    text: Text


class Caption(Interval):
    """Replace the displayed caption for this interval without changing the audio."""

    type: Literal["caption"]
    text: Text


class Mute(Interval):
    type: Literal["mute"]


class SoundEffect(Interval):
    type: Literal["sfx"]
    effect: Literal["click", "pop", "whoosh", "thump"]
    gain_db: float = Field(default=-18.0, ge=-60, le=0)


Action = Annotated[
    Cut | Zoom | Blur | Highlight | Title | Caption | Mute | SoundEffect,
    Field(discriminator="type"),
]


class EditPlan(Record):
    version: Literal["1.0"]
    source: Source
    output: Output = Field(default_factory=Output)
    layout: Layout = Field(default_factory=lambda: CenterCrop(type="center_crop"))
    regions: tuple[Region, ...] = Field(default=(), strict=False, max_length=128)
    actions: tuple[Action, ...] = Field(strict=False, max_length=MAX_ACTIONS)

    @model_validator(mode="after")
    def check_references(self):
        regions = {r.id for r in self.regions}
        if len(regions) != len(self.regions):
            raise ValueError("duplicate region id")
        for r in self.regions:
            if r.x + r.width > self.source.width or r.y + r.height > self.source.height:
                raise ValueError(f"region {r.id} exceeds source dimensions")
        if isinstance(self.layout, ScreenWithFacecam):
            refs = {self.layout.screen, self.layout.facecam}
            if len(refs) != 2 or not refs <= regions:
                raise ValueError("layout requires distinct, declared screen and facecam regions")

        ids = set()
        previous = {}
        removed = 0
        for a in sorted(self.actions, key=lambda a: a.start_frame):
            if a.id in ids:
                raise ValueError(f"duplicate action id {a.id}")
            ids.add(a.id)
            if a.end_frame > self.source.frames:
                raise ValueError(f"{a.id} exceeds source duration")
            if isinstance(a, (Zoom, Blur, Highlight)) and a.target not in regions:
                raise ValueError(f"{a.id} references an unknown region")
            if isinstance(a, Caption) and self.output.captions == "off":
                raise ValueError(f"{a.id} requires captions")
            if isinstance(a, Cut):
                removed += a.end_frame - a.start_frame
            if isinstance(a, (Cut, Zoom, Title, Caption)):
                last = previous.get(a.type)
                if last and last.end_frame > a.start_frame:
                    raise ValueError(f"overlapping {a.type} actions {last.id} and {a.id}")
                previous[a.type] = a
        if removed == self.source.frames:
            raise ValueError("cuts remove the entire source")
        return self


class Style(Record):
    """Portable display settings. Font names select local, allowlisted files."""

    accent: Literal["gold", "mint", "sky", "peach"] = "gold"
    font: Literal["auto", "vazirmatn", "noto_arabic", "dejavu"] = "auto"
    camera_position: Literal["left", "center", "right"] = "center"
    zoom_ramp_frames: int = Field(default=6, ge=1, le=30)

    @property
    def color(self):
        return {"gold": "#ffda44", "mint": "#64f3c3", "sky": "#77d5ff", "peach": "#ffb394"}[
            self.accent
        ]

    def font_file(self, override):
        if override is not None:
            return override
        return {
            "auto": None,
            "vazirmatn": "Vazirmatn-Bold.ttf",
            "noto_arabic": "NotoSansArabic-Bold.ttf",
            "dejavu": "DejaVuSans-Bold.ttf",
        }[self.font]


class StyledEditPlan(EditPlan):
    version: Literal["1.1"]
    style: Style


def style_for(plan):
    return plan.style if isinstance(plan, StyledEditPlan) else Style()


def json_schema(version="1.0"):
    model = {"1.0": EditPlan, "1.1": StyledEditPlan}[version]
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **model.model_json_schema(),
    }
