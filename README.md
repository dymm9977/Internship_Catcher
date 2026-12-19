# 实习抓手 · Internship Catcher

**简体中文** · [English](README.en.md)　|　[安装与试用](#start) · [功能速查](#features) · [长期跟踪](#track) · [开发接入](#integrate)

从小红书招聘笔记中找实习，把**值得投的岗位、匹配依据和原帖链接**放在一起。可以在 Codex 里问一次，也可以用 Excel 持续跟踪。

**默认只读标题和正文。** 用 Skill 时，由当前智能体筛选，无需另配 DeepSeek 密钥。真实检索需要 Chrome 和小红书登录。想先看效果，可以[运行离线示例](#start)。

## 用 Skill 找一份研究实习

假设你想在北京做大模型研究，尤其看重发论文的机会。在 Codex 里这样说就够了。

> 用 $internship-catcher 找近 14 天北京的大模型研究实习。只看文字，优先明确支持发论文的岗位。排除经验帖和全职岗。按匹配度排序，附原帖、原文依据和投递方式。条件不全的单列。

智能体按“北京 大模型预训练 实习”“北京 基模 科研实习”等关键词检索，合并重复笔记，拆分同帖中的不同岗位，再逐条核对要求。

**示例周报 · 虚构数据**

读了 4 篇笔记，排除 1 篇面经和 1 篇全职招聘。其余 2 篇提供了 3 个实习岗位。

| 结论 | 岗位 | 原文依据与建议 |
| --- | --- | --- |
| 优先投递 | 示例实验室 · 预训练实习生 | “北京，支持发表论文”。按笔记 A 的要求邮件投递，未写截止日。 |
| 符合 | 示例实验室 · 数据研究实习生 | 同一篇笔记 A 写明“北京，负责预训练数据研究”。论文政策未提及，可先询问。 |
| 待核实 | 示例团队 · 多模态研究实习生 | 笔记 B 只写了“工作地点及投递见图”。仅看文字无法确认城市和投递渠道。 |

实际清单会附原帖链接和可核实的发布日期。这个例子里，**北京是硬条件，发论文是偏好**。没写城市的岗位先放进“待核实”，没提论文的北京岗位仍可入选。

接着可以在同一段对话里提出两个要求。

1. **核对缺失信息**　“只列出需要我打开原帖看图的岗位，告诉我该核实什么。” 如果希望模型读图，可另行启用[图文审核](#screen)。
2. **整理本周行动**　“把已确认的岗位整理成一份 Markdown 周报，附来源，再列出我今天要做的事。” 文件和待办由有相应权限的宿主按要求创建。抓手不会自动投递或联系招聘方。

如果每周都要找同类岗位，继续用[命令行保存条件、更新 Excel 和设置定时任务](#track)。Skill 默认只在对话中交付，不会把这次结果自动同步到工作簿。

<a name="start"></a>

## 安装与试用

以下命令使用 **Windows PowerShell、Git、Python 3.12**。在同一终端依次执行。首次安装需要联网。

### 1. 先看一条完整结果

```powershell
git clone https://github.com/dymm9977/Internship_Catcher.git
Set-Location Internship_Catcher
$skill = ".\skills\internship-catcher"
python "$skill\scripts\run.py" setup
$root = if ($env:INTERNSHIP_CATCHER_HOME) { $env:INTERNSHIP_CATCHER_HOME } else { "$HOME\.internship-catcher" }
$py = Join-Path $root "venv\Scripts\python.exe"
& $py -m internship_catcher doctor
& $py examples/offline_search.py
```

`setup` 安装到用户独立环境，后续命令复用 `$py`。`doctor` 检查本机依赖与配置。离线示例使用固定笔记和模拟模型，无需扫码、密钥或 Excel。输出中 `records[0]` 是示例岗位，`evidence` 是原文依据，`warnings` 记录可能影响结果的情况。

### 2. 在 Codex 中启用 Skill

安装 Chrome 后执行以下命令，用自己的小红书账号扫码。已有同名 Skill 时保留原目录。只用命令行的用户可直接执行最后一行登录。

```powershell
$skills = Join-Path $HOME ".agents\skills"
New-Item -ItemType Directory -Force -Path $skills | Out-Null
if (-not (Test-Path "$skills\internship-catcher")) {
    Copy-Item -LiteralPath $skill -Destination $skills -Recurse
}
& $py "$skill\scripts\run.py" login
```

在 Codex 中新开对话，粘贴上面的 `$internship-catcher` 请求。若找不到 Skill，重启 Codex 并检查 [SKILL.md](skills/internship-catcher/SKILL.md) 是否已复制到 `~/.agents/skills/internship-catcher/`。

### 3. 点击「查看原帖」

Skill 的文字采集和模型精筛都提供两种地址。打开本机链接无需启动 FlowCalendar，浏览器可能仍需单独登录小红书。

| 地址 | 适合用途 |
| --- | --- |
| `open_url` | 在运行 Skill 的电脑上点击查看原帖。临时跳转参数只在内存里缓存 10 分钟，过期后按原关键词、标题重新查找，只打开 ID 完全一致的笔记。 |
| `source_url` | 引用、导出或分享。公开地址不含跳转参数，小红书可能要求重新查找该帖。 |

本机链接服务只监听 `127.0.0.1`，保留最近 512 个链接。重启电脑或链接失效后，可以对 Skill 说“请按这篇笔记的标题重新查找，只给我相同笔记 ID 的链接”。原帖被删除或设为私密时无法保证访问。直接用命令行时，可给 `collect` 或 `search` 加 `--local-links`。普通 SDK 和 ACPs 输出保持不变。

**从旧版升级**　拉取最新代码后，在仓库中重新执行第 1 步的 `setup`，并将新版 `SKILL.md` 和 `scripts/run.py` 同步到已安装的 Skill 目录。第 2 步默认保留已有目录。

已有旧链接时，从公开地址 `/explore/` 后取出 24 位笔记 ID，执行 `& $py -m internship_catcher link 笔记ID "原检索词" --title "原帖标题"`。它只检查搜索列表，不逐篇读取其他帖子。只知道标题也可以用标题做检索词，省略 `--title`。

<a name="features"></a>

## 功能速查

| 我想做什么 | 入口 | 产出 | 另需模型密钥 |
| --- | --- | --- | --- |
| 用自然语言找岗位、整理周报 | [Codex Skill](skills/internship-catcher/SKILL.md) | 当前智能体核对后的清单 | 默认无需 |
| 检查配置、预览流程、扫码 | `doctor` · `demo` · `login` | 本地诊断、流程说明、登录状态 | 无需 |
| 采集原文交给自己的智能体 | `collect` | `notes`，未经岗位审核 | 无需 |
| 找回旧笔记 | `link` | 同一笔记 ID 的新本机链接 | 无需 |
| 按条件精筛，按需看图 | [`search`](#screen) | `records`、证据、匹配理由 | 需要 |
| 查询已有表格、修改偏好、发起更新 | [`chat`](#track) | 对话、会话条件或长期条件 | 需要 |
| 更新投递表、查看运行结果 | `update-once` · `status` | Excel、增量统计、运行日志 | 更新需要 |
| 预览或注册 Windows 定时任务 | `schedule-preview` · `schedule-install` | 每隔两天自动更新 | 执行更新时需要 |
| 接入应用或其他智能体 | [Python SDK · ACPs](#integrate) | 结构化数据或跨进程任务结果 | 取决于所选能力 |

<a name="screen"></a>

## 采集原文与模型精筛

**只取文字**　例如想让自己的智能体完成上面的筛选，可以一次传入多个关键词。

```powershell
& $py -m internship_catcher collect "北京 大模型预训练 实习" "北京 基模 科研实习" --days 14 --limit 8
```

`collect` 支持 1–6 组关键词、近 1–365 天，最多读取 1–30 篇详情，默认近 30 天、上限 8 篇。`details_used` 是读取次数。日期过滤、重复内容和同帖多岗都会影响最终数量。`has_images=true` 表示有未读配图。

**内置模型精筛**　先创建本机配置，在打开的文件中填写 `DEEPSEEK_API_KEY` 并保存。用 `doctor` 确认 `api_key_configured` 为 `true`。可用 `DEEPSEEK_MODEL` 和 `DEEPSEEK_BASE_URL` 指定模型与服务地址。

```powershell
if (-not (Test-Path "$root\.env")) {
    Copy-Item .env.example "$root\.env"
}
notepad "$root\.env"
```

修改 [examples/request.json](examples/request.json) 里的研究方向、城市、时间和偏好。仅方向必填，还可以限制远程办公、指定机构类型。`search` 会规划关键词、审核证据，必要时在同一预算内补查一次。

```powershell
& $py -m internship_catcher search examples/request.json --text-only
```

- `search` 和 `collect` 都输出 JSON，不读写投递表。`search -` 支持从标准输入读取 UTF-8 JSON。
- `search`、`chat`、`update-once` 默认仅审核文字。需要看图时，确认模型支持图像且允许发送图片链接，再将 `--text-only` 换为 `--with-images`。长期启用可设 `CATCHER_INCLUDE_IMAGES=true`，命令行开关优先。`collect` 始终只返回文字和来源等元数据。

<a name="track"></a>

## 从一次查询到持续跟踪

沿用研究实习的例子，先配置好模型并登录。首次聊天加上 `--no-catch-up`，跳过启动时的到期补跑。

```powershell
& $py -m internship_catcher chat --no-catch-up
```

| 在终端里说 | 会发生什么 |
| --- | --- |
| 请长期记住，找近 14 天北京的大模型研究实习，优先支持发论文。 | 保存为后续更新的条件。只想临时调整时说“仅本次”。 |
| 按当前条件搜索并更新投递表。 | 检索、去重、更新 Excel，显示新增和更新数量。 |
| 表里哪些岗位明确支持发论文？附原帖。 | 查询已有工作簿，不重新搜索小红书。 |

默认工作簿为桌面的 `Internship_Inform.xlsx`，可通过 `EXCEL_PATH` 改路径。十列涵盖匹配情况、方向与岗位、发布与检查时间、单位、地点与远程、论文机会、投递渠道、摘要、原帖和个人备注。按发布时间排序，更新时保留“已投递”等手写备注。

输入 `exit` 退出聊天。之后可以按需执行以下命令，依次为按长期条件更新一次、查看运行状态、预览计划。

```powershell
& $py -m internship_catcher update-once
& $py -m internship_catcher status
& $py -m internship_catcher schedule-preview
```

确定时间后执行 `& $py -m internship_catcher schedule-install` 注册或更新 Windows 任务 `Internship_Catcher_Daily`。默认每两天北京时间 13:00 运行，调用 `update-once --unattended`。无人值守时不会等你扫码，需保持登录有效。

<a name="integrate"></a>

## 开发接入

**同一 Python 进程**　用 `InternshipClient` 直接取数据。以下示例用 `$py` 对应的环境运行，默认仅采集。调用 `screen_jobs()` 时才使用内置模型。

```python
from internship_catcher import CollectionRequest, InternshipClient, SearchRequest

client = InternshipClient()
batch = client.collect(CollectionRequest(queries=["北京 大模型实习"], days=14, limit=5))
for note in batch.notes:
    print(note.title, note.source_url)
print(batch.warnings)


def screen_jobs():
    request = SearchRequest(directions=["大模型基模研究"], locations=["北京"], days=14,
                            allow_remote=False, preferences=["优先支持论文发表"])
    return client.search(request, include_images=False)
```

**跨进程智能体协作**　[北邮 ACPs 接入指南](docs/acps.md)介绍了能力注册、ADP 发现与 AIP 任务委托。宿主可调用 `internship.collect` 获取笔记，或调用 `internship.search` 获取岗位证据，再自行决定是否归档。比如 FlowCalendar 本地集成版会在聊天里预览结果，点击后才保存文档或添加待办。日历界面独立于本仓库。

```powershell
& $py -m pip install -r requirements-acps.txt
& $py examples/acps_demo.py
```

演示使用虚构笔记和临时证书，在本机运行调用方、发现服务和抓手。双向 TLS 与任务通信实际执行。

<details>
<summary>从源码开发与测试</summary>

```powershell
python -m venv .venv
$dev = ".\.venv\Scripts\python.exe"
& $dev -m pip install -r requirements.lock.txt
& $dev -m pip install --no-deps -e .
& $dev -m pytest -q
```

要运行协议测试，在开发环境安装 `requirements-acps.txt` 后重新运行测试。可编辑安装的配置目录默认为仓库根目录。

</details>

## 排错与数据边界

| 遇到的问题 | 处理方式 |
| --- | --- |
| 结果为空或不完整 | 先看 `warnings` 和 `details_used`。日期未知、正文缺失或只在配图中出现的要求需要核对原帖。 |
| JSON 命令退出码为 2、4 或 5 | 2 检查参数与 JSON，4 重新执行 `login`，5 暂停采集并在普通浏览器按平台提示处理。`doctor` 不验证登录。 |
| Excel 被占用，状态为 `pending` | 关闭工作簿后重跑 `update-once`。上次待写入的结果会先重试。 |

- 普通安装和 Skill 默认使用 `~/.internship-catcher`。`INTERNSHIP_CATCHER_HOME` 可指定其他配置目录，`.data/` 存放运行状态。共享登录和配置时请使用同一目录。
- Skill 会把笔记交给宿主智能体。内置模型会收到相关条件和笔记，读表问答还会发送表格记录，可能包含个人备注。只处理有权访问的内容，遵守平台规则。请勿提交密钥、登录态、原始笔记或个人工作簿。
- [MIT 许可证](LICENSE) · 可选的 ACPs SDK 采用 [MulanPSL-2.0](https://github.com/AIP-PUB/ACPs-community/blob/a0bb0b510823a90f0fec3758b84b3347eae7ab0e/acps-sdk/LICENSE) · [反馈问题](https://github.com/dymm9977/Internship_Catcher/issues)
