"""Typed Pydantic v2 models for the OASIOS ReportModel."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, computed_field

REPORT_TYPE_PRESETS: dict[str, tuple[str, ...]] = {
    "monitoring": (
        "dashboard",
        "signals",
        "indicators",
        "trends",
        "claims",
        "signposts",
        "releases",
    ),
    "study": (
        "experiments",
        "scenarios",
        "evolution",
        "analysis",
        "hypotheses",
        "stress_test",
        "multi_asi_exploration",
    ),
    "full": (
        "dashboard",
        "experiments",
        "scenarios",
        "signals",
        "evolution",
        "analysis",
        "claims",
        "indicators",
        "hypotheses",
        "trends",
        "signposts",
        "releases",
        "stress_test",
        "multi_asi_exploration",
        "workbench",
    ),
    "scenarios_report": ("scenarios",),
    "signals_report": ("signals",),
}


class Action(BaseModel):
    priority: str
    area: str = "general"
    action: str
    rationale: str = ""
    trade_off: str = ""
    finding_ids: list[str] = Field(default_factory=list)


class Change(BaseModel):
    metric: str
    previous: Any = None
    current: Any = None
    delta: Any = None


class AnalysisPopulation(BaseModel):
    total: int
    well_formed: int
    complete_parameters: int
    unique_parameters: int
    replicate_count: int = 0


class Kpi(BaseModel):
    id: str
    label: str
    value: Optional[float | int] = None
    denominator: Optional[float | int] = None
    display: str
    n: int = 0
    context: str = ""
    population_stage: Optional[str] = None


class ChartSpec(BaseModel):
    type: str
    data: dict[str, Any] = Field(default_factory=dict)
    size_in: tuple[float, float] = (6.3, 2.8)
    palette_key: str = "default"


class Figure(BaseModel):
    number: Optional[int] = None
    title: str
    scope_line: str = ""
    reading_rule: str = ""
    n: int
    population_stage: Optional[str] = None
    chart_spec: Optional[ChartSpec] = None
    suppressed: bool = False
    suppression_reason: Optional[str] = None
    metric_ids: list[str] = Field(default_factory=list)


class Column(BaseModel):
    key: str
    label: str
    align: Literal["left", "center", "right"] = "left"


class Table(BaseModel):
    number: Optional[int] = None
    title: str
    n: int
    population_stage: Optional[str] = None
    columns: list[Column] = Field(default_factory=list)
    rows: list[list[Any]] = Field(default_factory=list)
    display_rows: list[list[str]] = Field(default_factory=list)
    max_rows: int = 15
    collapsed_identical_rows: int = 0
    appendix_ref: Optional[str] = None


class ScenarioCard(BaseModel):
    scenario_id: str
    title: str
    parameter_strip: dict[str, Any] = Field(default_factory=dict)
    regime_tags: list[str] = Field(default_factory=list)
    linked_signals: list[str] = Field(default_factory=list)
    horizon: Optional[str] = None
    model: Optional[str] = None
    seed: Optional[int] = None
    prompt_version: Optional[str] = None
    validator_status: Optional[str] = None
    epistemic_status: Optional[str] = None
    role: Optional[str] = None
    selection_rationale: Optional[str] = None


class Finding(BaseModel):
    id: str
    severity: str
    title: str = ""
    statement: str
    does_not_show: str = ""
    metric: Optional[str] = None
    figure_ref: Optional[str] = None
    value: Any = None
    threshold: Any = None
    ci_lo: Optional[float] = None
    ci_hi: Optional[float] = None


class Callout(BaseModel):
    kind: Literal["note", "caution", "reading_rule"] = "note"
    text: str


class Section(BaseModel):
    id: str
    title: str
    empty_reason: Optional[str] = None
    what_is_needed: Optional[str] = None
    kpis: list[Kpi] = Field(default_factory=list)
    callouts: list[Callout] = Field(default_factory=list)
    tables: list[Table] = Field(default_factory=list)
    figures: list[Figure] = Field(default_factory=list)
    cards: list[ScenarioCard] = Field(default_factory=list)

    @computed_field
    @property
    def is_empty(self) -> bool:
        has_active_figures = any(not f.suppressed for f in self.figures)
        has_rows = any(bool(t.rows or t.display_rows) for t in self.tables)
        return not (
            bool(self.kpis)
            or has_rows
            or has_active_figures
            or bool(self.cards)
        )


class ReportMeta(BaseModel):
    title: str
    report_type: Literal[
        "monitoring", "study", "full", "scenarios_report", "signals_report"
    ]
    version: str
    git_commit: str
    dirty: bool = False
    snapshot_hash: str
    scope: str
    reviewed_only: bool
    allow_unreviewed: bool = False
    allow_dirty: bool = False
    influence_model_version: str
    consistency_matrix_version: str
    prompt_versions: str
    schema_level: str
    metric_registry_version: str = "unavailable"
    thresholds_version: str = "unavailable"
    status: str = "preliminary"
    page_size: Literal["letter", "a4"] = "letter"
    generator: str = "oasios.report_model"
    generated_at: datetime


class ReportModel(BaseModel):
    meta: ReportMeta
    population: Optional[AnalysisPopulation] = None
    kpis: list[Kpi] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    changes: list[Change] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    appendices: list[Section] = Field(default_factory=list)
