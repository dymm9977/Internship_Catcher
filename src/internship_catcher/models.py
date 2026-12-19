"""Validated messages shared by Agents and tools; no file or network operations."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


def beijing_now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class MessageModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class CollectionRequest(MessageModel):
    """A host model supplies its own search phrases and evaluates the returned text."""

    queries: list[NonEmptyText] = Field(min_length=1, max_length=6)
    days: int = Field(default=30, ge=1, le=365)
    limit: int = Field(default=8, ge=1, le=30)


class SearchRequest(MessageModel):
    """Public search criteria. Empty lists impose no filter or preference."""

    directions: list[NonEmptyText] = Field(min_length=1)
    days: int = Field(default=30, ge=1, le=365)
    locations: list[NonEmptyText] = Field(default_factory=list)
    allow_remote: bool = True
    organization_types: list[NonEmptyText] = Field(default_factory=list)
    preferences: list[NonEmptyText] = Field(default_factory=list)


class SearchRequirements(SearchRequest):
    """Local CLI defaults retained for existing chat and scheduled updates."""

    directions: list[NonEmptyText] = Field(
        default_factory=lambda: ["RSI（递归自进化）", "WAM（动作世界模型）", "大模型基模"],
        min_length=1,
    )
    locations: list[NonEmptyText] = Field(default_factory=lambda: ["北京"])
    organization_types: list[NonEmptyText] = Field(default_factory=lambda: ["企业", "研究机构"])
    preferences: list[NonEmptyText] = Field(default_factory=lambda: ["能发表论文更好"])


class ChatMessage(MessageModel):
    role: Literal["user", "assistant"]
    content: str


class ConversationContext(MessageModel):
    requirements: SearchRequirements = Field(default_factory=SearchRequirements)
    summary: str = ""
    recent_messages: list[ChatMessage] = Field(default_factory=list)


class InteractionDecision(MessageModel):
    intent: Literal["chat", "query", "update_requirement", "search"]
    reply: str = ""
    requirements: SearchRequirements | None = None
    persist: bool = False

    @model_validator(mode="after")
    def check_action(self) -> Self:
        if self.intent == "update_requirement" and self.requirements is None:
            raise ValueError("A requirement update must supply complete requirements")
        if self.persist and (self.intent != "update_requirement" or self.requirements is None):
            raise ValueError("Only explicit requirement updates may persist")
        if self.intent == "chat" and not self.reply.strip():
            raise ValueError("A chat decision must include a reply")
        return self


class SearchBudget(MessageModel):
    """One mutable budget is shared by the initial search and its follow-up."""

    query_limit: int = Field(default=6, ge=1)
    detail_limit: int = Field(default=30, ge=1)
    images_per_note: int = Field(default=0, ge=0)
    queries_used: int = Field(default=0, ge=0)
    details_used: int = Field(default=0, ge=0)

    @property
    def has_capacity(self) -> bool:
        return self.queries_used < self.query_limit and self.details_used < self.detail_limit

    def consume_query(self) -> None:
        if self.queries_used >= self.query_limit:
            raise ValueError("Search query budget exhausted")
        self.queries_used += 1

    def consume_detail(self) -> None:
        if self.details_used >= self.detail_limit:
            raise ValueError("Note detail budget exhausted")
        self.details_used += 1


class NoteCandidate(MessageModel):
    note_id: str
    xsec_token: str = ""
    title: str = ""
    source_url: str


class LinkedNote(MessageModel):
    source_url: str

    @property
    def public_url(self) -> str:
        """Drop navigation tokens and fragments before crossing app boundaries."""
        return self.source_url.partition("?")[0].partition("#")[0]


class RawNote(LinkedNote):
    note_id: str
    title: str
    text: str = ""
    published_at: datetime | None = None
    checked_at: datetime = Field(default_factory=beijing_now)
    image_urls: list[str] = Field(default_factory=list)
    has_images: bool = False
    content_complete: bool = True


class NoteText(LinkedNote):
    note_id: str
    title: str
    text: str
    published_at: datetime | None
    checked_at: datetime
    has_images: bool


class CollectionResult(MessageModel):
    """Unreviewed evidence for a host agent. Never export browser or image URLs."""

    schema_version: Literal["1.0"] = "1.0"
    mode: Literal["text_only"] = "text_only"
    queries: list[str]
    details_used: int
    notes: list[NoteText]
    warnings: list[str]


class SearchBatch(MessageModel):
    notes: list[RawNote] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)

    def merged_with(self, other: "SearchBatch") -> "SearchBatch":
        notes = {note.note_id: note for note in [*self.notes, *other.notes]}
        return SearchBatch(
            notes=list(notes.values()),
            queries=[*self.queries, *other.queries],
            errors=[*self.errors, *other.errors],
        )


class Evidence(MessageModel):
    field: str
    quote: str
    source: Literal["text", "image"] = "text"
    image_index: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def check_image_reference(self) -> Self:
        if self.source == "image" and self.image_index is None:
            raise ValueError("Image evidence must identify its image")
        return self


class Opportunity(LinkedNote):
    record_id: str = Field(min_length=1)
    note_id: str
    position: str = Field(min_length=1)
    directions: list[str] = Field(default_factory=list)
    published_at: datetime | None = None
    checked_at: datetime = Field(default_factory=beijing_now)
    organization: str = "未知"
    location: str = "未知"
    remote: bool | None = None
    paper_opportunity: Literal["明确支持", "明确不支持", "未提及"] = "未提及"
    application_channels: list[str] = Field(default_factory=list)
    summary: str = ""
    match_status: Literal["符合", "待核实"] = "待核实"
    match_reason: str = ""
    evidence: list[Evidence] = Field(default_factory=list)


class SearchResult(MessageModel):
    """Serializable search output, independent of local persistence."""

    schema_version: Literal["1.0"] = "1.0"
    run_id: str = Field(default_factory=lambda: uuid4().hex)
    started_at: datetime
    requirements: SearchRequest
    queries_used: int = Field(ge=0)
    details_used: int = Field(ge=0)
    records: list[Opportunity]
    warnings: list[str] = Field(default_factory=list)


class InternshipRecord(Opportunity):
    personal_note: str = ""


class RecordChange(MessageModel):
    operation: Literal["insert", "update"]
    record: InternshipRecord


class MaintenancePlan(MessageModel):
    changes: list[RecordChange] = Field(default_factory=list)
    rejected: dict[str, str] = Field(default_factory=dict)
    follow_up: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_targets(self) -> Self:
        ids = [change.record.record_id for change in self.changes]
        if len(ids) != len(set(ids)):
            raise ValueError("A plan cannot change one record more than once")
        return self


class WriteResult(MessageModel):
    status: Literal["written", "pending"]
    added: int = Field(default=0, ge=0)
    updated: int = Field(default=0, ge=0)


class RunReport(MessageModel):
    run_id: str = Field(default_factory=lambda: uuid4().hex)
    started_at: datetime
    requirements: SearchRequirements
    status: Literal["written", "pending", "login_required", "failed"]
    result: WriteResult | None = None
    error: str | None = None
    queries_used: int = Field(default=0, ge=0)
    details_used: int = Field(default=0, ge=0)
    records: list[InternshipRecord] = Field(default_factory=list, exclude=True, repr=False)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if self.status in {"written", "pending"}:
            if self.result is None or self.result.status != self.status:
                raise ValueError("A write outcome requires the matching tool result")
        elif not self.error or self.result is not None:
            raise ValueError("A failed run requires an error and cannot claim a write result")
        return self
