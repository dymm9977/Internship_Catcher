# Internship Catcher · 实习抓手

**简体中文** · [English](README.en.md)

从小红书招聘笔记中筛选实习岗位，保留原帖、匹配理由和证据。默认只看标题和正文。你可以让自己的智能体筛选，也可以用内置模型审核并维护 Excel 投递表。

| 想做什么 | 使用方式 | 需要 DeepSeek 密钥 |
| --- | --- | --- |
| 先看输出样例 | [离线示例](examples/offline_search.py) | 否 |
| 按关键词收集笔记，交给宿主智能体筛选 | `collect` 或 [Agent Skill](skills/internship-catcher/SKILL.md) | 否 |
| 按条件筛选岗位并提取证据 | `search` 或 Python SDK | 是 |
| 管理 Excel、对话和定时更新 | `chat`、`update-once` | 是 |
| 让其他智能体发现并委托任务 | [ACPs 接入](docs/acps.md) | 取决于所选能力 |

## 快速体验

以下命令使用 Windows PowerShell、Git 和 Python 3.12。在同一个终端依次执行。离线示例使用虚构笔记和固定模型回复，无需账号、浏览器或密钥。

```powershell
git clone https://github.com/dymm9977/Internship_Catcher.git
Set-Location Internship_Catcher
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.lock.txt
& $python -m pip install --no-deps -e .
& $python examples/offline_search.py
```

成功后会输出 JSON。展开 `records` 可以看到示例实验室的“大模型预训练实习生”岗位，`evidence` 中保留了判断依据。检查 `warnings` 可了解是否有部分笔记读取或审核失败。

## 搜索真实笔记

安装 Chrome，用自己的小红书账号扫码。以下命令按最近 14 天筛选，最多读取 5 篇笔记详情。返回的 `notes` 还没有经过岗位审核，数量可能少于 5。

```powershell
& $python -m internship_catcher doctor
& $python -m internship_catcher login
& $python -m internship_catcher collect "北京 大模型实习" --days 14 --limit 5
```

`doctor` 只检查本地配置。若平台要求人工验证，请暂停采集，在普通浏览器按提示处理。只访问有权查看的内容，并遵守平台规则。

### 使用内置模型

将 [`.env.example`](.env.example) 复制为 `.env`，在本机填写 `DEEPSEEK_API_KEY`。编辑[请求示例](examples/request.json)中的方向、地点和偏好。下面两条命令任选一条，第一条采用默认设置，第二条启用图文审核。

```powershell
& $python -m internship_catcher search examples/request.json
& $python -m internship_catcher search examples/request.json --with-images
```

仅看文字时，模型不会收到图片或图片链接，图片里的独有信息可能遗漏。用 `--text-only` 强制只看文字。若希望长期启用图文审核，在 `.env` 中设 `CATCHER_INCLUDE_IMAGES=true`。命令行开关优先，`collect` 始终只返回文本与来源。

### 使用 Codex Skill

在仓库根目录执行。Skill 使用独立环境，首次安装需要联网。下面的命令会保留已有的同名 Skill。

```powershell
$skill = ".\skills\internship-catcher"
python "$skill\scripts\run.py" setup
$skills = Join-Path $HOME ".agents\skills"
New-Item -ItemType Directory -Force -Path $skills | Out-Null
if (-not (Test-Path "$skills\internship-catcher")) {
    Copy-Item -LiteralPath $skill -Destination $skills -Recurse
}
python "$skill\scripts\run.py" login
```

在 Codex 中试试这条请求。

> 用 $internship-catcher 找近两周北京的大模型研究实习，优先支持发表论文的岗位，附原帖和判断依据。把需要核实的单独列出。

### 使用 Python SDK

```python
from internship_catcher import InternshipClient, SearchRequest

client = InternshipClient()
request = SearchRequest(directions=["大模型预训练"], locations=["北京"], days=14)
result = client.search(request, include_images=False)
for job in result.records:
    print(job.match_status, job.organization, job.position, job.source_url)
print(result.warnings)
```

`search()` 同步返回结构化岗位，不读写 Excel。用 `result.model_dump_json()` 导出结果。只有方向必填，日期和地点等未确认信息应回到原帖核实。

### 维护本地工作簿

用 `& $python -m internship_catcher chat --no-catch-up` 启动对话，先说明期望长期保存的检索条件。用 `update-once` 更新工作簿，`status` 查看状态。默认文件为桌面的 `Internship_Inform.xlsx`，可通过 `EXCEL_PATH` 更改。更新时保留个人备注。文件被占用时先保存待写入计划，关闭工作簿后重新更新即可。

Windows 用户可先用 `schedule-preview` 核对计划，再用 `schedule-install` 注册。直接启动 `chat` 可能补跑到期任务。

## ACPs 互联与测试

以下示例启动独立的调用方、发现服务和实习抓手，用真实双向证书认证传递虚构任务。只运行基础测试时，直接执行最后一条命令即可。

```powershell
& $python -m pip install -r requirements-acps.txt
& $python examples/acps_demo.py
& $python -m pytest -q
```

`internship.collect` 返回待审核文本，`internship.search` 返回筛选后的岗位与证据。详见[本地部署与协议边界](docs/acps.md)。

## 数据与许可

- 运行状态保存在 `.data/`。源码可编辑安装默认使用项目根目录，普通安装和 Skill 默认使用 `~/.internship-catcher`。可通过 `INTERNSHIP_CATCHER_HOME` 指定其他目录。
- 真实审核会将检索条件和笔记文本发送给配置的模型服务。Skill 文本模式会把材料交给宿主智能体。分享前请移除联系方式，不要提交密钥、浏览器配置、二维码或个人工作簿。
- 项目采用 [MIT 许可证](LICENSE)。可选的北邮 ACPs SDK 使用 [MulanPSL-2.0](https://github.com/AIP-PUB/ACPs-community/blob/a0bb0b510823a90f0fec3758b84b3347eae7ab0e/acps-sdk/LICENSE)。
