"""Ten-column Excel storage. Stable identity and raw metadata stay in a sidecar."""
import hashlib
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from ..models import InternshipRecord, MaintenancePlan, WriteResult
from ..storage import read_json, write_json

HEADERS = ("匹配情况", "招聘技术方向/岗位名称", "发布时间/最近检查时间", "来源企业/机构",
           "工作地点/是否远程", "论文机会", "投递渠道", "帖子信息摘要", "原帖链接", "个人备注")

def lines(value):
    return str(value or '').split('\n')

def key(url, position):
    return hashlib.sha256((str(url).split('?')[0] + '|' + position.strip()).encode()).hexdigest()

def safe(value):
    # External spreadsheet values must remain text, including email/links starting with =.
    text = str(value or '')
    return "'" + text if text.startswith(('=', '+', '-', '@')) else text

class ExcelStore:
    def __init__(self, path: Path, state_dir: Path):
        self.path, self.state_dir = path, state_dir
        self.index_path = state_dir / 'excel-index.json'
        self.pending = state_dir / 'pending.json'

    def read(self):
        if not self.path.exists():
            return []
        workbook = load_workbook(self.path)
        try:
            sheet = workbook.active
            rows = list(sheet.values)
        finally:
            workbook.close()
        if not rows or all(v is None for row in rows for v in row):
            return []
        if tuple(rows[0][:10]) != HEADERS:
            raise ValueError('Excel 表头与约定十列不符，保留原文件，请先检查列名。')
        index = read_json(self.index_path, {})
        result, seen = [], set()
        for row in rows[1:]:
            cells = list(row[:10]) + [None] * max(0, 10 - len(row))
            if not any(v is not None for v in cells):
                continue
            position = lines(cells[1])[-1].removeprefix('岗位：')
            identity = key(cells[8], position)
            if identity in seen:
                raise ValueError('存在重复岗位标识，停止自动更新以保留原记录。')
            seen.add(identity)
            payload = index.get(identity, {'record_id': identity, 'note_id': str(cells[8]).split('?')[0].rstrip('/').split('/')[-1],
                'position': position, 'source_url': str(cells[8] or '')})
            record = InternshipRecord.model_validate(payload)
            record.position, record.source_url = position, str(cells[8] or '')
            record.directions = lines(cells[1])[0].removeprefix('方向：').split('、') if len(lines(cells[1])) > 1 else []
            record.match_status = '符合' if str(cells[0]).startswith('符合') else '待核实'
            record.match_reason = '\n'.join(lines(cells[0])[1:])
            record.organization = str(cells[3] or '未知')
            location_lines = lines(cells[4])
            record.location = location_lines[0]
            remote = location_lines[-1]
            record.remote = True if remote == '远程：支持' else False if remote == '远程：不支持' else None
            paper = lines(cells[5])[0]
            record.paper_opportunity = paper if paper in ('明确支持', '明确不支持') else '未提及'
            record.application_channels = lines(cells[6]) if cells[6] != '未提及' else []
            record.summary, record.personal_note = str(cells[7] or ''), str(cells[9] or '')
            for part in lines(cells[2]):
                if part.startswith('发布：'):
                    text = part.removeprefix('发布：')
                    record.published_at = datetime.fromisoformat(text).replace(tzinfo=ZoneInfo('Asia/Shanghai')) if text != '未知' else None
                elif part.startswith('检查：'):
                    record.checked_at = datetime.fromisoformat(part.removeprefix('检查：')).replace(tzinfo=ZoneInfo('Asia/Shanghai'))
            result.append(record)
        return result

    def apply(self, plan):
        records = self.read()
        by_id = {record.record_id: record for record in records}
        by_key = {key(r.source_url, r.position): r for r in records}
        from collections import Counter
        incoming_counts = Counter(change.record.note_id for change in plan.changes)
        by_note = {}
        for record in records:
            by_note.setdefault(record.note_id, []).append(record)
        added = updated = 0
        for change in plan.changes:
            incoming = change.record.model_copy(deep=True)
            previous = by_id.get(incoming.record_id) or by_key.get(key(incoming.source_url, incoming.position))
            if previous is None and incoming_counts[incoming.note_id] == 1 and len(by_note.get(incoming.note_id, [])) == 1:
                previous = by_note[incoming.note_id][0]
            if change.operation == 'update' and previous is None:
                raise ValueError('更新目标无法唯一定位，保留原表。')
            if previous:
                incoming.record_id, incoming.personal_note = previous.record_id, previous.personal_note
                updated += 1
                by_id.pop(previous.record_id)
            else:
                incoming.personal_note = ''
                added += 1
            by_id[incoming.record_id] = incoming
            by_key[key(incoming.source_url, incoming.position)] = incoming
        records = sorted(by_id.values(), key=lambda r: r.published_at.timestamp() if r.published_at else float('-inf'), reverse=True)
        write_json(self.pending, plan.model_dump(mode='json'))
        temporary = self.path.with_name(self.path.stem + '.' + uuid4().hex + '.xlsx')
        workbook = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            workbook = load_workbook(self.path) if self.path.exists() else Workbook()
            sheet = workbook.active
            sheet.delete_rows(1, sheet.max_row)
            sheet.append(HEADERS)
            stamp = lambda value: value.astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M') if value else '未知'
            for r in records:
                paper_evidence = [e.quote for e in r.evidence if 'paper' in e.field or '论文' in e.field]
                values = [r.match_status + '\n' + r.match_reason,
                    '方向：' + '、'.join(r.directions) + '\n岗位：' + r.position,
                    '发布：' + stamp(r.published_at) + '\n检查：' + stamp(r.checked_at),
                    r.organization, r.location + '\n远程：' + ('未知' if r.remote is None else '支持' if r.remote else '不支持'),
                    r.paper_opportunity + ('\n' + '；'.join(paper_evidence) if paper_evidence else ''),
                    '\n'.join(r.application_channels) or '未提及', r.summary, r.source_url, r.personal_note]
                sheet.append([safe(v) for v in values])
            sheet.freeze_panes = 'A2'
            sheet.auto_filter.ref = sheet.dimensions
            widths = (25, 34, 27, 25, 25, 35, 36, 70, 35, 35)
            for i, width in enumerate(widths, 1):
                from openpyxl.utils import get_column_letter
                sheet.column_dimensions[get_column_letter(i)].width = width
            for row in sheet:
                for cell in row:
                    cell.alignment = Alignment(vertical='top', wrap_text=True)
                    cell.font = Font(name='微软雅黑', size=11)
            for cell in sheet[1]:
                cell.fill = PatternFill('solid', fgColor='244B69')
                cell.font = Font(name='微软雅黑', color='FFFFFF', bold=True)
            for row in sheet.iter_rows(min_row=2):
                if str(row[8].value or '').startswith('https://'):
                    row[8].hyperlink = row[8].value
                sheet.row_dimensions[row[0].row].height = 100
            workbook.save(temporary)
            workbook.close()
            os.replace(temporary, self.path)
            write_json(self.index_path, {key(r.source_url, r.position): r.model_dump(mode='json') for r in records})
            self.pending.unlink(missing_ok=True)
            return WriteResult(status='written', added=added, updated=updated)
        except PermissionError:
            return WriteResult(status='pending')
        finally:
            if workbook:
                workbook.close()
            temporary.unlink(missing_ok=True)

    def retry_pending(self):
        if self.pending.exists():
            result = self.apply(MaintenancePlan.model_validate(read_json(self.pending, {})))
            if result.status == 'pending':
                raise RuntimeError('Excel 仍被占用，已保留待写入数据，请关闭文件后重试。')
