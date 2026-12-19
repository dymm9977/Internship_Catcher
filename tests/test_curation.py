from types import SimpleNamespace
from internship_catcher.agents.curator import CuratorAgent, Assessment, AssessedRecord
from internship_catcher.models import RawNote, SearchBatch, SearchRequirements, RecordChange, MaintenancePlan, InternshipRecord, Evidence
from internship_catcher.tools.excel import ExcelStore


def candidate(**updates):
    values=dict(record_id='temporary',note_id='n1',position='研究岗位',source_url='https://example.com/n1',
        is_internship=None,direction_match=True,screening_reason='未明确是否实习',
        match_status='符合',location='北京',organization='研究机构',personal_note='模型自动写入的内容',
        evidence=[Evidence(field='direction',quote='递归自进化')])
    values.update(updates)
    return AssessedRecord(**values)


def review(record):
    result=Assessment(recruiting=True,reason='招聘',records=[record])
    agent=CuratorAgent(SimpleNamespace(generate=lambda *a,**kw:result))
    return agent.review(SearchRequirements(),SearchBatch(notes=[RawNote(note_id='n1',title='招聘',text='递归自进化',source_url='https://example.com/n1')]),[])


def test_unrelated_application_jobs_are_rejected():
    assert not review(candidate(direction_match=False)).changes


def test_unspecified_internship_is_pending_and_model_cannot_fill_personal_notes():
    plan=review(candidate())
    assert len(plan.changes)==1
    assert plan.changes[0].record.match_status=='待核实'
    assert '是否接受实习' in plan.changes[0].record.match_reason
    assert plan.changes[0].record.personal_note==''


def test_excel_insert_also_keeps_personal_notes_user_owned(tmp_path):
    store=ExcelStore(tmp_path/'book.xlsx',tmp_path/'state')
    record=InternshipRecord(record_id='r',note_id='n',position='科研实习',source_url='https://example.com/n',personal_note='模型填充')
    store.apply(MaintenancePlan(changes=[RecordChange(operation='insert',record=record)]))
    assert store.read()[0].personal_note==''

def test_followup_does_not_repeat_model_calls_for_unchanged_notes():
    from internship_catcher.agents.curator import CuratorAgent, Assessment
    from internship_catcher.models import RawNote, SearchBatch, SearchRequirements
    calls=[]
    def generate(*args,**kwargs):
        calls.append(1)
        return Assessment(recruiting=False,reason='非招聘内容')
    from types import SimpleNamespace
    agent=CuratorAgent(SimpleNamespace(generate=generate))
    first=RawNote(note_id='n1',title='first',source_url='https://example.com/n1')
    second=RawNote(note_id='n2',title='second',source_url='https://example.com/n2')
    req=SearchRequirements()
    agent.review(req,SearchBatch(notes=[first]),[])
    agent.review(req,SearchBatch(notes=[first,second]),[])
    assert len(calls)==2

def test_single_role_title_change_keeps_identity_and_personal_note(tmp_path):
    from openpyxl import load_workbook
    from internship_catcher.tools.excel import ExcelStore
    from internship_catcher.models import InternshipRecord, RecordChange, MaintenancePlan
    store=ExcelStore(tmp_path/'book.xlsx',tmp_path/'state')
    old=InternshipRecord(record_id='old-id',note_id='same-note',position='研究实习生（世界模型）',source_url='https://example.com/same-note')
    store.apply(MaintenancePlan(changes=[RecordChange(operation='insert',record=old)]))
    wb=load_workbook(store.path);wb.active.cell(2,10).value='已投递';wb.save(store.path);wb.close()
    renamed=old.model_copy(update={'record_id':'new-generated-id','position':'研究实习生（World Model）'})
    result=store.apply(MaintenancePlan(changes=[RecordChange(operation='insert',record=renamed)]))
    records=store.read()
    assert result.added==0 and result.updated==1
    assert len(records)==1
    assert records[0].record_id=='old-id' and records[0].personal_note=='已投递'
