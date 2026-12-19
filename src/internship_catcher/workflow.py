"""Core coordination is executable; live side effects stay behind tool adapters."""

from dataclasses import dataclass, field

from .agents.curator import CuratorAgent
from .agents.interaction import InteractionAgent
from .agents.search import SearchAgent
from .config import Settings
from .errors import LoginRequired
from .llm import DeepSeekClient
from .memory import MemoryStore
from .models import RunReport, SearchRequirements, beijing_now
from .pipeline import collect_and_review
from .tools.excel import ExcelStore
from .tools.xiaohongshu import XiaohongshuClient


@dataclass
class Application:
    settings: Settings
    interaction: InteractionAgent
    search: SearchAgent
    curator: CuratorAgent
    memory: MemoryStore
    excel: ExcelStore
    xhs: XiaohongshuClient
    session_requirements: SearchRequirements | None = field(default=None, init=False)

    def chat(self, message: str) -> str:
        context = self.memory.load_context()
        if self.session_requirements is not None:
            context = context.model_copy(update={"requirements": self.session_requirements})
        decision = self.interaction.decide(message, context)

        if decision.intent == "query":
            reply = self.interaction.answer(message, context, self.excel.read())
        elif decision.intent == "update_requirement":
            assert decision.requirements is not None  # Enforced by the message schema.
            self.session_requirements = decision.requirements
            if decision.persist:
                self.memory.save_requirements(decision.requirements)
            reply = decision.reply or ("已更新持续检索需求。" if decision.persist else "已更新本次会话需求。")
        elif decision.intent == "search":
            requirements = decision.requirements or context.requirements
            report = self.update_once(requirements)
            assert report.result is not None  # update_once returns after the write adapter.
            status = "已写入 Excel" if report.result.status == "written" else "Excel 待写入"
            lines = [f"本轮查阅 {report.details_used} 篇。{status}，新增 {report.result.added} 条，更新 {report.result.updated} 条。"]
            records = sorted(report.records, key=lambda record: (
                record.match_status == "符合",
                record.published_at.timestamp() if record.published_at else float("-inf"),
            ), reverse=True)
            for index, record in enumerate(records[:5], start=1):
                lines.append(f"{index}. [{record.match_status}] {record.position}｜{record.organization}｜{record.location}")
                if record.summary:
                    lines.append("   " + record.summary)
                lines.append("   " + record.source_url)
            if len(records) > 5:
                lines.append(f"本轮共整理 {len(records)} 条岗位，上面展示前 5 条。")
            if not records:
                lines.append("本轮没有可收录的岗位。")
            if report.warnings:
                lines.append("提示：" + report.warnings[0])
            reply = "\n".join(lines)
        else:
            reply = decision.reply

        self.memory.append_turn(message, reply)
        try:
            self.memory.compact_if_needed()
        except Exception as exc:
            print("历史摘要暂未更新，下次重试：" + type(exc).__name__)
        return reply

    def update_once(self, requirements: SearchRequirements | None = None) -> RunReport:
        from .service import ensure_service
        # Real adapters need the service; in-memory test ports do not.
        try:
            if isinstance(self.xhs, XiaohongshuClient):
                ensure_service(self.settings)
            return self._update_once(requirements)
        except Exception as exc:
            self.memory.save_run(RunReport(started_at=beijing_now(),
                requirements=requirements or self.memory.load_requirements(),
                status="login_required" if isinstance(exc, LoginRequired) else "failed",
                error=str(exc)))
            raise

    def _update_once(self, requirements: SearchRequirements | None = None) -> RunReport:
        with self.memory.update_lock():
            started_at = beijing_now()
            # Take a snapshot: requirement changes during a run apply to the next run.
            current = (requirements or self.memory.load_requirements()).model_copy(deep=True)
            self.excel.retry_pending()
            if not self.xhs.check_login():
                raise LoginRequired("小红书登录已失效，请先扫码登录。")
            plan, budget = collect_and_review(
                current, self.settings, self.search, self.curator,
                existing=self.excel.read(), on_batch=self.memory.save_batch,
            )

            result = self.excel.apply(plan)
            report = RunReport(
                started_at=started_at, requirements=current, status=result.status, result=result,
                queries_used=budget.queries_used, details_used=budget.details_used,
                records=[change.record for change in plan.changes],
                warnings=plan.warnings,
            )
            self.memory.save_run(report)
            return report


def build_application(settings: Settings) -> Application:
    """Wire dependencies without calling a model, service or workbook."""
    llm = DeepSeekClient(settings)
    xhs = XiaohongshuClient(settings.xhs_base_url)
    return Application(
        settings=settings,
        interaction=InteractionAgent(llm),
        search=SearchAgent(llm, xhs, progress=print),
        curator=CuratorAgent(llm, progress=print),
        memory=MemoryStore(
            settings.state_dir, llm,
            trigger=settings.summary_trigger_rounds, keep=settings.recent_rounds,
        ),
        excel=ExcelStore(settings.excel_path, settings.state_dir),
        xhs=xhs,
    )
