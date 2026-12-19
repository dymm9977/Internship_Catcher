"""Shared, bounded search workflow. Callers own persistence and browser setup."""

from collections.abc import Callable, Sequence

from .agents.curator import CuratorAgent
from .agents.search import SearchAgent
from .config import Settings
from .models import (
    InternshipRecord, MaintenancePlan, SearchBatch, SearchBudget, SearchRequest,
)


def collect_and_review(
    requirements: SearchRequest,
    settings: Settings,
    search: SearchAgent,
    curator: CuratorAgent,
    *,
    existing: Sequence[InternshipRecord] = (),
    on_batch: Callable[[SearchBatch], None] | None = None,
) -> tuple[MaintenancePlan, SearchBudget]:
    """Run one search and at most one evidence follow-up on the same budget."""
    budget = SearchBudget(
        query_limit=settings.max_queries,
        detail_limit=settings.max_details,
        images_per_note=settings.max_images if settings.include_images else 0,
    )
    batch = search.collect(requirements, budget)
    if on_batch:
        on_batch(batch)
    plan = curator.review(requirements, batch, existing)
    if plan.follow_up and budget.has_capacity:
        extra = search.collect(requirements, budget, follow_up=plan.follow_up)
        batch = batch.merged_with(extra)
        if on_batch:
            on_batch(batch)
        plan = curator.review(requirements, batch, existing)
    if plan.follow_up:
        plan.warnings.append("补查次数或预算已达上限，未确认的信息保留为待核实。")
    plan.warnings = [*batch.errors, *plan.warnings]
    return plan, budget
