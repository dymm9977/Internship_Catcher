"""Windows scheduling and catch-up use the same anchored interval."""
import subprocess
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .models import beijing_now
from .storage import read_json


def first_trigger(settings):
    return datetime.fromisoformat(settings.schedule_start_date + 'T' + settings.daily_time).replace(tzinfo=ZoneInfo(settings.timezone))


def schedule_preview(settings):
    return {'time': settings.daily_time, 'timezone': settings.timezone,
        'interval_days': settings.schedule_interval_days,
        'start_date': settings.schedule_start_date,
        'command': subprocess.list2cmdline([sys.executable, '-m', 'internship_catcher', 'update-once', '--unattended'])}


def register_schedule(settings):
    def quote(text):
        return "'" + str(text).replace("'", "''") + "'"
    python = sys.executable
    start = first_trigger(settings).astimezone()
    script = "$action=New-ScheduledTaskAction -Execute " + quote(python) + " -Argument '-m internship_catcher update-once --unattended' -WorkingDirectory " + quote(settings.project_root)
    script += "; $trigger=New-ScheduledTaskTrigger -Daily -DaysInterval " + str(settings.schedule_interval_days) + " -At ([datetime]" + quote(start.isoformat()) + ")"
    script += "; $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)"
    description = f'每{settings.schedule_interval_days}天北京时间{settings.daily_time}更新实习信息'
    script += "; Register-ScheduledTask -TaskName 'Internship_Catcher_Daily' -Action $action -Trigger $trigger -Settings $settings -Description " + quote(description) + " -Force | Out-Null"
    subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', '$ErrorActionPreference=\'Stop\'; ' + script], check=True,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def catch_up_needed(settings):
    now = beijing_now()
    start = first_trigger(settings)
    if now < start:
        return False
    period = timedelta(days=settings.schedule_interval_days)
    cutoff = start + ((now - start) // period) * period
    runs = settings.state_dir / 'runs'
    if not runs.exists():
        return True
    successes = [read_json(p, {}) for p in runs.glob('*.json')]
    return not any(r.get('status') == 'written' and datetime.fromisoformat(r['started_at']) >= cutoff for r in successes)
