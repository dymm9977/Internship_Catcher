# Internship Catcher · 实习抓手

从小红书招聘笔记中整理实习岗位，保留原帖链接、匹配理由和证据。默认只看文字，图文审核按需开启。可以作为 Agent Skill 使用，也可以通过 Python SDK、命令行或 ACPs 接入其他系统。

## 快速体验

以下命令使用 Windows PowerShell、Git 和 Python 3.12。离线示例用虚构笔记和固定模型回复演示检索、审核、证据提取和 JSON 输出。安装依赖后，无需登录或配置密钥。

```powershell
git clone https://github.com/dymm9977/Internship_Catcher.git
Set-Location Internship_Catcher
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.lock.txt
& $python -m pip install --no-deps -e .
& $python examples/offline_search.py
```

示例中的一个岗位会返回以下字段，实际输出还包括岗位 ID、时间、原文证据等。

```json
{
  "position": "大模型预训练实习生",
  "organization": "示例实验室",
  "location": "北京",
  "match_status": "符合",
  "source_url": "https://example.org/notes/demo"
}
```

## 选择使用方式

| 入口 | 使用场景 | Excel |
| --- | --- | --- |
| [实习抓手 Skill](skills/internship-catcher/SKILL.md) | 让宿主智能体检索并审核笔记 | 不读写 |
| [ACPs 接入](docs/acps.md) | 按能力发现实习抓手并委托异步任务 | 不读写 |
| `internship-catcher collect "搜索词"` | 取回待审核文本，无需模型密钥 | 不读写 |
| `InternshipClient.search()` | 在 Python 应用中取回结构化结果 | 不读写 |
| `internship-catcher search request.json` | 其他程序通过命令行取得 JSON | 不读写 |
| `chat`、`update-once` | 本地对话、查询和维护工作簿 | 按需读写 |

## 作为 Agent Skill 使用

使用 Python 3.12 或更新版本和本机 Chrome。在仓库根目录安装。先运行 `setup`，再复制 Skill 文件夹，独立环境会保存在 `~/.internship-catcher/venv`。

```powershell
$skill = ".\skills\internship-catcher"
python "$skill\scripts\run.py" setup
$skills = Join-Path $HOME ".agents\skills"
New-Item -ItemType Directory -Force -Path $skills | Out-Null
if (-not (Test-Path "$skills\internship-catcher")) {
    Copy-Item -LiteralPath $skill -Destination $skills -Recurse
}
python "$skill\scripts\run.py" doctor
python "$skill\scripts\run.py" login
python "$skill\scripts\run.py" collect "北京 大模型实习" "北京 预训练实习" --days 14 --limit 8
```

在加载了该 Skill 的会话里可以直接输入

> 用 $internship-catcher 找近两周北京的大模型研究实习，优先支持发表论文的岗位，附原帖和判断依据。

默认文本模式由宿主智能体生成关键词、筛选和汇总，无需额外 DeepSeek 密钥。结果中的 `notes` 是原始笔记，`has_images` 标记未读取的图片。`--limit` 控制详情读取次数，不保证岗位数量。内置模型审核另用 `search`，需要配置密钥。两种方式都需要有效的小红书登录。

## 只看文字（默认）

默认审核标题和正文，不向模型发送配图或图片地址。正文能独立证明条件时，帖子带图不影响匹配。图中独有的信息可能遗漏。浏览器打开原帖时仍可能加载网页图片。

| 使用方式 | 仅看文字 | 图文审核 |
| --- | --- | --- |
| Skill | 直接说“只看文字”，或用默认的 `collect` | 明确说“使用内置模型看图和正文” |
| `search`、`chat`、`update-once` | `--text-only` | `--with-images` |
| Python SDK | `client.search(request, include_images=False)` | `client.search(request, include_images=True)` |
| .env 和定时任务 | `CATCHER_INCLUDE_IMAGES=false` | `CATCHER_INCLUDE_IMAGES=true` |

单次开关优先于配置。用 `doctor` 查看 `include_images`。图文模式每帖最多发送 6 张图。`collect` 始终只输出文本，不调用模型。

## 真实检索

先完成快速体验中的安装步骤，并安装 Google Chrome。使用有权访问的账号与内容，遵守平台规则，遇到验证时在浏览器中手动处理。

```powershell
& $python -m internship_catcher doctor
& $python -m internship_catcher login
& $python -m internship_catcher collect "北京 大模型实习" --limit 3
```

如需内置模型审核，将 `.env.example` 复制为 `.env`，填写 `DEEPSEEK_API_KEY`。默认模型是 `deepseek-flash`。检索智能体制定查询计划，审核智能体筛选岗位，必要时最多补查一轮，两轮共享检索预算。

```powershell
& $python -m internship_catcher search examples/request.json
```

`doctor` 检查依赖和配置，不验证账号或网络。登录命令启动本地采集服务并在需要时展示二维码。如需在可见浏览器中登录，可在首次启动服务前使用另一终端运行 `python -m internship_catcher.browser_service --headed`，使用同一虚拟环境。

### Python 接入

```python
from internship_catcher import InternshipClient, LoginRequired, SearchRequest

client = InternshipClient()
request = SearchRequest(
    directions=["大模型基模研究"],
    locations=["北京"],
    days=14,
    allow_remote=False,
    preferences=["优先支持论文发表的岗位"],
)
try:
    result = client.search(request, progress=print)
except LoginRequired:
    print("请先运行 internship-catcher login")
else:
    for job in result.records:
        print(job.match_status, job.position, job.organization, job.source_url)
    print(result.warnings)
```

`search()` 是同步调用。默认不输出进度，可传入回调。桌面和 Web 应用应在工作线程或独立进程执行。使用默认采集服务时，同一工作目录的 SDK 检索与本地更新共用浏览器和互斥锁。锁被占用时抛出 `filelock.Timeout`。

### 输入与输出

- `directions` 必填，至少一个非空方向。默认检索近 30 天，`days` 可取 1 到 365。
- `locations`、`organization_types` 为空表示不限。允许远程时，明确支持远程的岗位可以跨地点匹配。`preferences` 表示软偏好。
- 结果版本为 `1.0`，包括 `run_id`、`started_at`、`requirements`、`queries_used`、`details_used`、`records`、`warnings`。用 `result.model_dump_json()` 导出，用 `SearchResult.model_validate_json()` 还原。
- `record_id` 由原帖 ID 和去掉首尾空白的岗位名称生成。重复检索可按此去重。岗位改名或跨帖时仍需核实。每条记录保留匹配状态、投递渠道和证据。未知信息可能为空或标为待核实。
- `records=[]` 表示本轮未收录岗位。部分检索或审核失败会返回警告，登录失效和整体失败会抛出异常。调用方应先检查警告，再决定是否归档。
- 通过 `SearchRequest.model_json_schema()` 和 `SearchResult.model_json_schema()` 可取得接口定义。参见[请求示例](examples/request.json)和[离线示例](examples/offline_search.py)。

命令行 `search` 接受 UTF-8 JSON 文件路径，传 `-` 时从标准输入读取。它和 `collect` 成功时都只在标准输出写一份 JSON，错误写到标准错误。退出码 0 表示成功，1 表示运行失败，2 表示输入无效，4 表示需要登录，5 表示平台限制访问，需停止并按平台提示处理。

## 本地工作簿

```powershell
& $python -m internship_catcher chat --no-catch-up
& $python -m internship_catcher update-once
& $python -m internship_catcher status
& $python -m internship_catcher schedule-preview
```

聊天和定时更新沿用本地检索偏好，可在聊天中要求长期修改。默认工作簿为用户桌面的 `Internship_Inform.xlsx`，可用 `EXCEL_PATH` 指定。首次使用建议指定独立文件。更新保留个人备注，工作簿被占用时保存待写入计划，`update-once` 返回 3。关闭工作簿后再次更新会先重试。

`chat` 默认可能补跑到期更新，使用 `--no-catch-up` 跳过。Windows 上可在核对预览后用 `schedule-install` 注册或更新计划任务。

## 数据边界

- SDK 不读取聊天记录、本地检索偏好和工作簿，不保存原始笔记或运行报告。真实采集需要本地浏览器配置、服务日志和锁文件。
- 本地模式将配置、登录状态、工作簿索引和历史记录放在本机。源码可编辑安装时默认工作目录为项目根目录，普通安装时为用户目录的 `.internship-catcher`。可用环境变量 `INTERNSHIP_CATCHER_HOME` 指定。配置读取该目录的 `.env`，运行状态位于 `.data/`。
- `search` 和本地模型审核会将检索条件和笔记文本发给配置的模型服务，只有开启图文审核才附加图片链接。`collect` 只返回文本和来源，宿主智能体会接收这些材料。对外返回的原帖链接移除查询参数和片段，部分原帖可能需要登录后查看。摘要与原文仍可能含有联系方式，分享前请核对。
- 不要提交密钥、浏览器配置、二维码、个人工作簿、原始采集内容或运行日志。

## 测试与贡献

在仓库根目录运行 `& $python -m pytest -q`。测试使用虚构数据和本地模拟服务。安装[可选 ACPs 依赖](docs/acps.md)后会额外验证跨进程发现、证书校验和任务回传。

欢迎提交 Issue 或 Pull Request。报告问题时请附上操作系统、Python 版本、复现步骤和脱敏后的错误信息。涉及采集逻辑的改动请附上离线测试，避免上传真实笔记或个人信息。

## 许可证

本项目代码使用 [MIT 许可证](LICENSE)。可选的[北邮 ACPs SDK](https://github.com/AIP-PUB/ACPs-community/tree/a0bb0b510823a90f0fec3758b84b3347eae7ab0e/acps-sdk)使用其自身的 [MulanPSL-2.0 许可证](https://github.com/AIP-PUB/ACPs-community/blob/a0bb0b510823a90f0fec3758b84b3347eae7ab0e/acps-sdk/LICENSE)。
