from internship_catcher.agents.search import SearchAgent, QueryPlan
from internship_catcher.models import SearchRequirements, SearchBudget, NoteCandidate, RawNote


def test_initial_collection_reserves_shared_capacity_for_followup():
    class LLM:
        def generate(self, *args, **kwargs):
            return QueryPlan(queries=[f'query{i}' for i in range(6)])

    class XHS:
        def search(self, keyword):
            return [NoteCandidate(note_id=f'{keyword}-{i}', source_url=f'https://example.com/{keyword}/{i}') for i in range(20)]

        def detail(self, card):
            return RawNote(note_id=card.note_id, title=card.note_id, source_url=card.source_url)

    agent=SearchAgent(LLM(), XHS())
    budget=SearchBudget()
    first=agent.collect(SearchRequirements(), budget)
    assert len(first.queries) >= 3
    assert budget.queries_used < budget.query_limit
    assert budget.details_used < budget.detail_limit
    second=agent.collect(SearchRequirements(), budget, follow_up=['补查'])
    assert second.notes
    assert budget.queries_used <= budget.query_limit
    assert budget.details_used <= budget.detail_limit
