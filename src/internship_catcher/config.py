"""Project-local settings. Loading them does not create state or open services."""

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field

from .models import MessageModel


_root = Path(__file__).resolve().parents[2]
PROJECT_ROOT = _root if (_root / "pyproject.toml").exists() else Path.home() / ".internship-catcher"


class Settings(MessageModel):
    project_root: Path = PROJECT_ROOT
    excel_path: Path = Path.home() / "Desktop" / "Internship_Inform.xlsx"
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    xhs_base_url: str = "http://127.0.0.1:18061"
    timezone: str = "Asia/Shanghai"
    daily_time: str = "13:00"
    schedule_interval_days: int = Field(default=2, ge=1)
    schedule_start_date: str = "2026-11-04"
    max_queries: int = Field(default=6, ge=1)
    max_details: int = Field(default=30, ge=1)
    include_images: bool = False
    max_images: int = Field(default=6, ge=1)
    summary_trigger_rounds: int = 20
    recent_rounds: int = 10

    @property
    def state_dir(self) -> Path:
        return self.project_root / ".data"


def load_settings(project_root: Path | None = None) -> Settings:
    if project_root is None:
        project_root = Path(os.getenv("INTERNSHIP_CATCHER_HOME", PROJECT_ROOT)).resolve()
    load_dotenv(project_root / ".env", override=False)
    return Settings(
        project_root=project_root,
        excel_path=Path(os.environ["EXCEL_PATH"]) if os.getenv("EXCEL_PATH") else Settings.model_fields["excel_path"].default,
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
        include_images=os.getenv("CATCHER_INCLUDE_IMAGES", "false"),
        xhs_base_url=os.getenv("XHS_BASE_URL", "http://127.0.0.1:18061"),
    )
