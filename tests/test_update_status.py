from types import SimpleNamespace
from internship_catcher.config import Settings
from internship_catcher.models import RunReport, WriteResult, SearchRequirements, beijing_now
from internship_catcher.cli import main


def test_scheduled_update_does_not_report_success_when_excel_is_pending(tmp_path,monkeypatch):
    settings=Settings(project_root=tmp_path)
    report=RunReport(started_at=beijing_now(),requirements=SearchRequirements(),
        status='pending',result=WriteResult(status='pending'))
    monkeypatch.setattr('internship_catcher.cli.load_settings',lambda:settings)
    monkeypatch.setattr('internship_catcher.cli.build_application',lambda s:SimpleNamespace(update_once=lambda:report))
    assert main(['update-once','--unattended'])==3
    assert '尚未写入' in (settings.state_dir/'update.log').read_text(encoding='utf-8')


def test_status_does_not_confuse_last_failure_with_current_execution(tmp_path,monkeypatch,capsys):
    from internship_catcher.storage import write_json
    from filelock import FileLock
    settings=Settings(project_root=tmp_path)
    write_json(settings.state_dir/'runs'/'failed.json',{'status':'failed','error':'browser closed'})
    monkeypatch.setattr('internship_catcher.cli.load_settings',lambda:settings)
    with FileLock(str(settings.state_dir/'update.lock')):
        assert main(['status'])==0
    import json
    result=json.loads(capsys.readouterr().out)
    assert result['running'] is True
    assert result['latest_completed_run']['status']=='failed'
