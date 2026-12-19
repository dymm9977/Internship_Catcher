from pydantic import BaseModel
from ..models import InteractionDecision
from ..prompts import INTERACTION_SYSTEM

class Answer(BaseModel):
    reply: str

class InteractionAgent:
    def __init__(self, llm):
        self.llm = llm

    def decide(self, message, context):
        return self.llm.generate(INTERACTION_SYSTEM + "\n临时搜索用 search 并提供完整 requirements；只有明确长期更改用 update_requirement、persist=true。明确要求查找、搜索或刷新招聘信息用 search；只问已有表格里的内容用 query。",
            {'message': message, 'context': context.model_dump(mode='json')}, InteractionDecision)

    def answer(self, message, context, records):
        return self.llm.generate('根据提供的当前表格回答用户，引用原帖链接。未记录的信息明确说未知，不把历史摘要当成岗位事实。',
            {'question': message, 'context': context.model_dump(mode='json'),
             'records': [dict(r.model_dump(mode='json'), source_url=r.public_url)
                         for r in records]}, Answer).reply
