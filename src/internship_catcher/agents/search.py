from itertools import zip_longest
from datetime import timedelta
from pydantic import BaseModel, Field
from ..errors import LoginRequired, VerificationRequired
from ..models import SearchBatch, SearchBudget, beijing_now
from ..prompts import SEARCH_SYSTEM

class QueryPlan(BaseModel):
    queries: list[str] = Field(min_length=1)

class SearchAgent:
    def __init__(self, llm, xhs, *, progress=None):
        self.llm, self.xhs = llm, xhs
        self.progress = progress
        self.seen = set()

    def collect(self, requirements, budget, follow_up=None):
        if follow_up is None:
            self.seen = set()
        remaining = budget.query_limit - budget.queries_used
        query_allowance = remaining if follow_up is not None else min(remaining, len(requirements.directions))
        detail_ceiling = budget.detail_limit
        # 为补查预留部分详情额度，初搜与补查共用总预算。
        if follow_up is None and query_allowance < remaining:
            detail_ceiling = budget.details_used + max(1, (budget.detail_limit - budget.details_used) * 2 // 3)
        planned = self.llm.generate(SEARCH_SYSTEM + '为每个技术方向至少设计一条简短搜索词，按方向轮流排列；用中文全称及缩写，加入实习/招聘。只搜索岗位，不搜索求职经验。',
            {'requirements': requirements.model_dump(), 'follow_up': follow_up,
             'max_queries': query_allowance}, QueryPlan)
        return self.fetch(
            planned.queries[:query_allowance], requirements.days, budget,
            detail_ceiling=detail_ceiling, supplement=bool(follow_up),
        )

    def fetch(
        self, queries: list[str], days: int, budget: SearchBudget, *,
        detail_ceiling: int, supplement: bool = False,
    ) -> SearchBatch:
        """Fetch explicit keywords round-robin, without invoking the model."""
        result = SearchBatch()
        groups = []
        for query in queries:
            budget.consume_query()
            result.queries.append(query)
            if self.progress:
                self.progress('搜索：' + query)
            try:
                groups.append(self.xhs.search(query))
            except (LoginRequired, VerificationRequired):
                raise
            except Exception as exc:
                result.errors.append('搜索失败：' + query + ' ' + type(exc).__name__)
        cutoff = beijing_now() - timedelta(days=days)
        for cards in zip_longest(*groups):
            for card in cards:
                if card is None or card.note_id in self.seen or budget.details_used >= detail_ceiling:
                    continue
                self.seen.add(card.note_id)
                budget.consume_detail()
                try:
                    note = self.xhs.detail(card)
                    if note.published_at and note.published_at < cutoff:
                        continue
                    # Text completeness is independent of whether the post contains images.
                    limit = budget.images_per_note
                    result.notes.append(note.model_copy(update={
                        "has_images": bool(note.image_urls) or note.has_images,
                        "content_complete": note.content_complete and (
                            not limit or len(note.image_urls) <= limit
                        ),
                        "image_urls": note.image_urls[:limit],
                    }))
                except (LoginRequired, VerificationRequired):
                    raise
                except Exception as exc:
                    result.errors.append('读取笔记失败：' + card.note_id + ' ' + type(exc).__name__)
        # A failed follow-up must not discard usable initial results.
        if not supplement and not result.notes and result.errors:
            raise RuntimeError('未能获得可核实内容：' + '；'.join(result.errors))
        return result
