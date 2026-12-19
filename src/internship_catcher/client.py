"""Python entry point for applications that own their search results."""

from collections.abc import Callable
from contextlib import contextmanager, nullcontext

from filelock import FileLock

from .agents.curator import CuratorAgent
from .agents.search import SearchAgent
from .config import Settings, load_settings
from .errors import LoginRequired
from .llm import DeepSeekClient
from .models import (
    CollectionRequest, CollectionResult, InternshipRecord, NoteText, Opportunity,
    SearchBudget, SearchRequest, SearchResult, beijing_now,
)
from .pipeline import collect_and_review
from .service import ensure_service
from .tools.xiaohongshu import XiaohongshuClient


def _public_record(record: InternshipRecord) -> Opportunity:
    fields = record.model_dump(exclude={"personal_note"})
    # Local browser navigation may need xsec_token. Downstream clients do not.
    fields["source_url"] = record.public_url
    return Opportunity.model_validate(fields)


class InternshipClient:
    """Search without opening a workbook or reading or saving user conversations."""

    def __init__(self, settings: Settings | None = None, *, source=None, llm=None):
        self.settings = settings if settings is not None else load_settings()
        self._manage_browser = source is None
        self.source = XiaohongshuClient(self.settings.xhs_base_url) if source is None else source
        self.llm = DeepSeekClient(self.settings) if llm is None else llm

    @contextmanager
    def _session(self):
        # The default source shares one browser page with scheduled CLI jobs.
        if self._manage_browser:
            ensure_service(self.settings)
            self.settings.state_dir.mkdir(parents=True, exist_ok=True)
            lock = FileLock(self.settings.state_dir / "update.lock", timeout=0)
        else:
            lock = nullcontext()
        with lock:
            if not self.source.check_login():
                raise LoginRequired("小红书登录已失效，请先扫码登录。")
            yield

    def collect(self, request: CollectionRequest) -> CollectionResult:
        """Collect text for the host agent without a model key or spreadsheet."""
        request = CollectionRequest.model_validate(request.model_dump())
        queries = list(dict.fromkeys(request.queries))
        budget = SearchBudget(
            query_limit=self.settings.max_queries,
            detail_limit=min(self.settings.max_details, request.limit),
        )
        with self._session():
            batch = SearchAgent(None, self.source).fetch(
                queries[:budget.query_limit], request.days, budget,
                detail_ceiling=budget.detail_limit,
            )
        if len(queries) > budget.query_limit:
            batch.errors.append("已达到本地搜索词上限，部分搜索词未执行。")
        return CollectionResult(
            queries=batch.queries, details_used=budget.details_used, warnings=batch.errors,
            notes=[
                NoteText(
                    note_id=note.note_id, title=note.title, text=note.text,
                    source_url=note.public_url, published_at=note.published_at,
                    checked_at=note.checked_at, has_images=note.has_images,
                )
                for note in batch.notes
            ],
        )

    def search(
        self, request: SearchRequest, *, progress: Callable[[str], None] | None = None,
        include_images: bool | None = None,
    ) -> SearchResult:
        """Return all reviewed opportunities. Login and service errors propagate."""
        requirements = SearchRequest.model_validate(request.model_dump())
        settings = self.settings
        if include_images is not None:
            if not isinstance(include_images, bool):
                raise TypeError("include_images must be a boolean")
            settings = settings.model_copy(update={"include_images": include_images})
        started_at = beijing_now()
        with self._session():
            # Seen note IDs and model assessments are scoped to one request.
            plan, budget = collect_and_review(
                requirements, settings,
                SearchAgent(self.llm, self.source, progress=progress),
                CuratorAgent(self.llm, progress=progress),
            )
        return SearchResult(
            started_at=started_at, requirements=requirements,
            queries_used=budget.queries_used, details_used=budget.details_used,
            records=[_public_record(change.record) for change in plan.changes],
            warnings=plan.warnings,
        )
