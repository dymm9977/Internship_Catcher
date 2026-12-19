"""Assess notes, then apply deterministic evidence, location and identity rules."""

from collections import defaultdict
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, Field

from ..models import (
    InternshipRecord, MaintenancePlan, RawNote, RecordChange, SearchRequest,
)
from ..prompts import CURATOR_SYSTEM


class AssessedRecord(InternshipRecord):
    is_internship: bool | None
    direction_match: bool
    screening_reason: str


class Assessment(BaseModel):
    recruiting: bool
    reason: str
    records: list[AssessedRecord] = Field(default_factory=list)
    follow_up: list[str] = Field(default_factory=list)


def _screen(
    requirements: SearchRequest, note: RawNote, candidate: AssessedRecord,
) -> InternshipRecord | str:
    """Return a verified record or a rejection reason."""
    if not candidate.direction_match or candidate.is_internship is False:
        return candidate.screening_reason

    local = not requirements.locations or any(
        place in candidate.location for place in requirements.locations
    )
    known = candidate.location not in ("未知", "未提及", "")
    if known and not local and (not requirements.allow_remote or candidate.remote is False):
        return "工作地点不符合且不满足远程条件"

    # The collector owns provenance. The model cannot set a user's notes or IDs.
    fields = candidate.model_dump(include=set(InternshipRecord.model_fields))
    fields.update(
        personal_note="", note_id=note.note_id, source_url=note.source_url,
        checked_at=note.checked_at, published_at=note.published_at,
        record_id=uuid5(NAMESPACE_URL, note.note_id + ":" + candidate.position.strip()).hex,
    )
    record = InternshipRecord.model_validate(fields)
    record.evidence = [
        e for e in record.evidence
        if e.source == "text" or (e.image_index is not None and e.image_index <= len(note.image_urls))
    ]
    if not any("paper" in e.field.lower() or "论文" in e.field for e in record.evidence):
        record.paper_opportunity = "未提及"
    if candidate.is_internship is None:
        record.match_reason += "；原帖未明确是否接受实习，须核实"

    remote = requirements.allow_remote and record.remote is True
    if (
        candidate.is_internship is None or not (local or remote)
        or record.published_at is None or record.organization.startswith("未知")
        or not record.evidence or not note.content_complete
    ):
        record.match_status = "待核实"
    return record


class CuratorAgent:
    def __init__(self, llm, *, progress=None):
        self.llm = llm
        self.progress = progress
        self._assessments = {}

    def _assess(self, requirements: SearchRequest, note: RawNote) -> Assessment:
        key = (requirements.model_dump_json(), note.model_dump_json())
        if key in self._assessments:
            return self._assessments[key]
        data = note.model_dump(mode="json", exclude={"image_urls"})
        data["source_url"] = note.public_url
        rule = (
            "图片证据仅限实际收到的图片，按顺序从 1 开始编号。"
            if note.image_urls else
            "只使用标题和正文，证据来源只能是 text。不得推测配图内容。"
            "文字证据充分时，有配图不影响匹配；关键信息仅指向图片时标为待核实。"
        )
        assessment = self.llm.generate(
            CURATOR_SYSTEM + "\n" + rule, {"requirements": requirements.model_dump(), "note": data},
            Assessment, image_urls=note.image_urls,
        )
        if len(self._assessments) >= 100:
            self._assessments.clear()
        self._assessments[key] = assessment
        return assessment

    def review(self, requirements, batch, existing) -> MaintenancePlan:
        by_note = defaultdict(list)
        by_role = defaultdict(set)
        for old in existing:
            by_note[old.note_id].append(old)
            by_role[old.organization, old.position].add(old.note_id)

        changes, rejected, follow_up, warnings = [], {}, [], []
        for note in batch.notes:
            if self.progress:
                self.progress("审核：" + note.title)
            try:
                assessment = self._assess(requirements, note)
            except Exception as exc:
                warnings.append(f"审核失败：{note.note_id} {type(exc).__name__}")
                continue

            if not assessment.recruiting or not assessment.records:
                rejected[note.note_id] = assessment.reason
                continue
            follow_up.extend(assessment.follow_up)
            previous = by_note[note.note_id]
            for candidate in assessment.records:
                result = _screen(requirements, note, candidate)
                if isinstance(result, str):
                    rejected[note.note_id] = result
                    continue
                record = result
                match = next(
                    (r for r in previous if r.position.strip() == record.position.strip()), None
                )
                # Preserve identity if a single-role note is reworded.
                if match is None and len(previous) == len(assessment.records) == 1:
                    match = previous[0]
                if match:
                    record.record_id = match.record_id
                if by_role[record.organization, record.position] - {note.note_id}:
                    record.match_reason += "；疑似跨帖重复，请核实"
                changes.append(RecordChange(operation="update" if match else "insert", record=record))

        if batch.notes and not changes and not rejected and warnings:
            raise RuntimeError("所有候选审核失败。")
        return MaintenancePlan(
            changes=changes, rejected=rejected, follow_up=follow_up, warnings=warnings,
        )
