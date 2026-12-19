"""Exercise the SDK with fictional notes and fixed model responses."""

from pathlib import Path

from internship_catcher import InternshipClient, SearchRequest, Settings
from internship_catcher.agents.curator import Assessment
from internship_catcher.agents.search import QueryPlan
from internship_catcher.models import NoteCandidate, RawNote, beijing_now


class DemoSource:
    def check_login(self):
        return True

    def search(self, keyword):
        return [NoteCandidate(note_id="demo", source_url="https://example.org/notes/demo")]

    def detail(self, card):
        return RawNote(
            note_id=card.note_id, source_url=card.source_url, published_at=beijing_now(),
            title="示例实验室招聘", text="北京招大模型预训练实习生，支持发表论文。",
        )


class DemoModel:
    def generate(self, system, payload, response_model, **kwargs):
        if response_model is QueryPlan:
            return QueryPlan(queries=["北京 大模型预训练 实习"])
        assert response_model is Assessment
        note = payload["note"]
        return Assessment.model_validate({
            "recruiting": True, "reason": "明确招聘实习生",
            "records": [{
                "record_id": "placeholder", "note_id": note["note_id"],
                "source_url": note["source_url"], "organization": "示例实验室",
                "position": "大模型预训练实习生", "location": "北京", "remote": False,
                "directions": ["大模型基模研究"], "paper_opportunity": "明确支持",
                "is_internship": True, "direction_match": True, "match_status": "符合",
                "screening_reason": "明确招实习", "match_reason": "地点、研究方向符合",
                "evidence": [{"field": "岗位、地点、论文", "quote": note["text"]}],
            }],
        })


if __name__ == "__main__":
    request = SearchRequest.model_validate_json(Path(__file__).with_name("request.json").read_bytes())
    client = InternshipClient(Settings(), source=DemoSource(), llm=DemoModel())
    print(client.search(request).model_dump_json(indent=2))
