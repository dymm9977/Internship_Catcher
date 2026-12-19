from datetime import timedelta
from unittest.mock import patch
from pydantic import BaseModel
import pytest
from internship_catcher.tools.excel import ExcelStore, HEADERS
from internship_catcher.models import InternshipRecord, RecordChange, MaintenancePlan, beijing_now
from internship_catcher.memory import MemoryStore, Summary
from openpyxl import load_workbook

def record(name, days=0):
    return InternshipRecord(record_id=name, note_id=name, position=name,
        published_at=beijing_now()-timedelta(days=days), source_url='https://www.xiaohongshu.com/explore/'+name)

def plan(*records):
    return MaintenancePlan(changes=[RecordChange(operation='insert', record=r) for r in records])

def test_excel_sort_idempotence_and_manual_notes(tmp_path):
    store=ExcelStore(tmp_path/'book.xlsx',tmp_path/'state')
    assert store.apply(plan(record('old',3),record('new'))).added==2
    wb=load_workbook(store.path);ws=wb.active
    assert tuple(c.value for c in ws[1])==HEADERS
    assert 'new' in ws.cell(2,2).value
    ws.cell(2,10).value='已联系，勿覆盖';wb.save(store.path);wb.close()
    assert store.apply(plan(record('new'),record('old',3))).added==0
    rows=store.read()
    assert len(rows)==2 and rows[0].personal_note=='已联系，勿覆盖'

def test_locked_excel_durable_pending_and_retry(tmp_path):
    store=ExcelStore(tmp_path/'book.xlsx',tmp_path/'state')
    store.apply(plan(record('old',3)))
    original=store.path.read_bytes()
    import os
    replace=os.replace
    def fail_target(src,dst):
        if dst==store.path: raise PermissionError('occupied')
        return replace(src,dst)
    with patch('internship_catcher.tools.excel.os.replace',side_effect=fail_target):
        assert store.apply(plan(record('new'))).status=='pending'
    assert store.path.read_bytes()==original and store.pending.exists()
    store.retry_pending()
    assert len(store.read())==2 and not store.pending.exists()
    store.retry_pending()
    assert len(store.read())==2

def test_memory_summary_restart_and_failed_cursor(tmp_path):
    class LLM:
        def generate(self,*args,**kwargs):return Summary(summary='用户偏好研究实习')
    memory=MemoryStore(tmp_path,LLM())
    for i in range(21):memory.append_turn(str(i),'answer')
    memory.compact_if_needed()
    restored=MemoryStore(tmp_path,LLM())
    assert len(restored.turns())==21
    assert len(restored.load_context().recent_messages)==20
    assert restored.load_context().summary=='用户偏好研究实习'
    for i in range(11):memory.append_turn(str(i),'answer')
    before=(tmp_path/'summary.json').read_bytes()
    with patch.object(memory.llm,'generate',side_effect=RuntimeError('offline')):
        with pytest.raises(RuntimeError):memory.compact_if_needed()
    assert (tmp_path/'summary.json').read_bytes()==before

def test_explicit_requirements_persist(tmp_path):
    from internship_catcher.models import SearchRequirements
    memory=MemoryStore(tmp_path,None)
    memory.save_requirements(SearchRequirements(locations=['上海']))
    assert MemoryStore(tmp_path,None).load_requirements().locations==['上海']

def test_image_evidence_requires_index():
    from internship_catcher.models import Evidence
    with pytest.raises(ValueError):Evidence(field='论文',quote='可发论文',source='image')

def test_model_repairs_invalid_json_once(tmp_path, monkeypatch):
    import httpx
    from internship_catcher.config import Settings
    from internship_catcher.llm import DeepSeekClient
    monkeypatch.setenv('DEEPSEEK_API_KEY','test-only')
    calls=[]
    class Reply(BaseModel):
        reply:str
    def handle(request):
        calls.append(request)
        return httpx.Response(200,json={'choices':[{'message':{'content':'bad' if len(calls)==1 else '{"reply":"ok"}'}}]})
    real_client=httpx.Client
    with patch('internship_catcher.llm.httpx.Client',side_effect=lambda **kw:real_client(transport=httpx.MockTransport(handle),**kw)):
        result=DeepSeekClient(Settings(project_root=tmp_path)).generate('reply',{},Reply)
    assert result.reply=='ok' and len(calls)==2

def test_before_summary_trigger_context_is_not_silently_lost(tmp_path):
    memory=MemoryStore(tmp_path,None)
    for i in range(20):memory.append_turn(str(i),'answer')
    assert len(memory.load_context().recent_messages)==40
