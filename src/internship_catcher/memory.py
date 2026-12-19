"""Append-only conversations, rolling summary and separate durable requirements."""
import json
from contextlib import contextmanager
from filelock import FileLock
from pydantic import BaseModel
from .models import ConversationContext, ChatMessage, SearchRequirements
from .storage import read_json, write_json

class Summary(BaseModel):
    summary: str

class MemoryStore:
    def __init__(self, state_dir, llm, trigger=20, keep=10):
        self.state_dir, self.llm, self.trigger, self.keep = state_dir, llm, trigger, keep

    @contextmanager
    def locked(self, name):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with FileLock(str(self.state_dir / (name + '.lock')), timeout=0):
            yield

    def update_lock(self):
        return self.locked('update')

    def load_requirements(self):
        return SearchRequirements.model_validate(read_json(self.state_dir / 'requirements.json', {}))

    def save_requirements(self, requirements):
        with self.locked('requirements'):
            write_json(self.state_dir / 'requirements.json', requirements.model_dump(mode='json'))

    def turns(self):
        path = self.state_dir / 'chat.jsonl'
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

    def load_context(self):
        with self.locked('chat'):
            turns = self.turns()
            summary = read_json(self.state_dir / 'summary.json', {'cursor': 0, 'summary': ''})
            recent = turns[max(summary['cursor'], len(turns) - self.trigger):]
        messages = [ChatMessage(role=role, content=turn[role]) for turn in recent for role in ('user', 'assistant')]
        return ConversationContext(requirements=self.load_requirements(), summary=summary['summary'], recent_messages=messages)

    def append_turn(self, user, assistant):
        with self.locked('chat'):
            with (self.state_dir / 'chat.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps({'user': user, 'assistant': assistant}, ensure_ascii=False) + '\n')
                stream.flush()
                import os
                os.fsync(stream.fileno())

    def compact_if_needed(self):
        with self.locked('chat'):
            turns = self.turns()
            previous = read_json(self.state_dir / 'summary.json', {'cursor': 0, 'summary': ''})
            if len(turns) - previous['cursor'] <= self.trigger:
                return
            boundary = len(turns) - self.keep
            result = self.llm.generate('将旧摘要与新增对话合并成简洁摘要，保留用户目标和决定。岗位事实以后以实时表格为准。',
                {'previous': previous['summary'], 'turns': turns[previous['cursor']:boundary]}, Summary)
            write_json(self.state_dir / 'summary.json', {'cursor': boundary, 'summary': result.summary})

    def save_batch(self, batch):
        for note in batch.notes:
            write_json(self.state_dir / 'notes' / (note.note_id + '.json'), note.model_dump(mode='json'))

    def save_run(self, report):
        write_json(self.state_dir / 'runs' / (report.run_id + '.json'), report.model_dump(mode='json'))
