# Internship Catcher · 实习抓手

[简体中文](README.md) · **English**　|　[Get started](#start) · [Feature guide](#features) · [Track over time](#track) · [Integrate](#integrate)

Find internship openings in Xiaohongshu posts. See **which roles fit, what the recruiter actually said, and where to apply**. Ask once in Codex or keep an Excel tracker up to date.

**Text only by default.** The Skill lets your current agent review titles and post text without a separate DeepSeek key. Live searches require Chrome and a Xiaohongshu account. To try it without signing in, [run the offline example](#start).

## Find a research internship with the Skill

Suppose you want to work on large language models in Beijing and would like to publish a paper. Try this in Codex.

> Use $internship-catcher to find LLM research internships in Beijing posted in the last 14 days. Read text only. Prioritize teams that explicitly support publishing papers. Exclude interview stories and full-time jobs. Rank matches with a source link, a quote and application instructions. List uncertain leads separately.

The agent searches with Chinese phrases such as “北京 大模型预训练 实习” and “北京 基模 科研实习”, removes duplicate posts, separates roles advertised together and checks each one against your criteria.

**Sample weekly digest · Fictional data**

Four posts reviewed. One interview story and one full-time listing were excluded. The remaining two posts advertised three internships.

| Decision | Role | Evidence and next step |
| --- | --- | --- |
| Apply first | Example Lab · Pretraining intern | “Beijing, publication supported.” Apply by email as directed in post A. No deadline stated. |
| Match | Example Lab · Data research intern | The same post A says “Beijing, research on pretraining data.” Ask about publishing before applying. |
| Verify | Example Team · Multimodal research intern | Post B says “See image for location and application details.” The city and application channel are still unknown. |

Live results include source links and publication dates when available. In this example, **Beijing is required and publication support is preferred**. Missing evidence about the city puts a role on hold. Missing evidence about publishing affects its rank.

Continue in the same conversation.

1. **Check gaps.** “Which posts should I open to inspect the images? Tell me what to check in each.” You can also opt into [image review](#screen).
2. **Plan the week.** “Write a Markdown digest of confirmed openings with sources and a short list of things to do today.” The host agent can create files or tasks on request if it has permission. The catcher never applies or contacts recruiters for you.

For a recurring search, [save the criteria and schedule Excel updates from the CLI](#track). The Skill delivers results in chat by default. Its shortlist does not sync to Excel automatically.

<a name="start"></a>

## Get started

These instructions use **Windows PowerShell, Git and Python 3.12**. Run the steps in the same terminal. Initial installation requires internet access.

### 1. Inspect a complete result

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

`setup` installs the package in a private environment. Later commands reuse its interpreter via `$py`. The `doctor` command checks local dependencies and settings. The offline example uses a fictional post and a fixed model response, so it needs no account, API key or spreadsheet. Inspect `records[0]` for the role, `evidence` for quotes and `warnings` for any gaps.

### 2. Enable the Skill in Codex

Install Chrome, then run the commands below and scan the QR code with your Xiaohongshu account. The copy step preserves any existing Skill with the same name. For CLI use alone, run only the last line to sign in.

```powershell
$skills = Join-Path $HOME ".agents\skills"
New-Item -ItemType Directory -Force -Path $skills | Out-Null
if (-not (Test-Path "$skills\internship-catcher")) {
    Copy-Item -LiteralPath $skill -Destination $skills -Recurse
}
& $py "$skill\scripts\run.py" login
```

Start a new Codex chat and paste the `$internship-catcher` prompt above. If the Skill is missing, restart Codex and check that [SKILL.md](skills/internship-catcher/SKILL.md) was copied into `~/.agents/skills/internship-catcher/`.

### 3. Open the original post

Both text collection and model screening in the Skill provide two links. FlowCalendar is optional. Your browser may ask you to sign in to Xiaohongshu separately.

| Field | When to use it |
| --- | --- |
| `open_url` | Open the post on the computer running the Skill. Navigation parameters are cached in memory for ten minutes. After that, the helper searches again by keyword and title and only opens an exact post ID match. |
| `source_url` | Cite, export or share a public URL. This omits navigation parameters, so Xiaohongshu may require a fresh search. |

The helper listens only on `127.0.0.1` and keeps the latest 512 links. After a restart or an expired link, ask the Skill to find that title again and return a link only for the same post ID. Deleted or private posts may be unavailable. CLI users can opt in with `--local-links` on `collect` or `search`. Standard SDK and ACPs results are unchanged.

**Upgrading**　Pull the latest source, rerun the `setup` command from step 1 inside the repository and copy the updated `SKILL.md` and `scripts/run.py` into the installed Skill folder. Step 2 preserves existing folders by default.

For old links, copy the 24-character ID after `/explore/` and run `& $py -m internship_catcher link NOTE_ID "original query" --title "post title"`. This checks search results without fetching unrelated detail pages. If you only have the title, use it as the query and omit `--title`.

<a name="features"></a>

## Feature guide

| Goal | Entry point | Result | Extra model key |
| --- | --- | --- | --- |
| Ask for a shortlist or weekly digest | [Codex Skill](skills/internship-catcher/SKILL.md) | Roles reviewed by your current agent | No by default |
| Check settings, preview the workflow or sign in | `doctor` · `demo` · `login` | Local diagnostics, workflow overview or session | No |
| Collect posts for another agent | `collect` | Unreviewed `notes` | No |
| Recover an old post | `link` | Fresh local link for the exact same post ID | No |
| Screen roles with optional image review | [`search`](#screen) | `records`, evidence and match reasons | Yes |
| Ask about saved jobs, change preferences or refresh | [`chat`](#track) | Answers, session preferences or saved criteria | Yes |
| Refresh Excel or inspect a run | `update-once` · `status` | Workbook, counts and progress log | For updates |
| Preview or register a Windows task | `schedule-preview` · `schedule-install` | Refresh every other day | At update time |
| Connect another app or agent | [Python SDK · ACPs](#integrate) | Structured results or a delegated task | Depends on capability |

<a name="screen"></a>

## Collect text or screen jobs

**Collect text.** Pass multiple search phrases to retrieve material for your own agent.

```powershell
& $py -m internship_catcher collect "北京 大模型预训练 实习" "北京 基模 科研实习" --days 14 --limit 8
```

`collect` accepts 1–6 phrases, a window of 1–365 days and a limit of 1–30 detail pages. Defaults are 30 days and 8 pages. `details_used` counts pages read. Date filters, duplicates and posts listing multiple roles affect the job count. `has_images=true` indicates unread images.

**Use built-in screening.** Create a local configuration file, enter `DEEPSEEK_API_KEY` in the editor and save. Run `doctor` to check that `api_key_configured` is `true`. Set `DEEPSEEK_MODEL` and `DEEPSEEK_BASE_URL` to select a model and endpoint.

```powershell
if (-not (Test-Path "$root\.env")) {
    Copy-Item .env.example "$root\.env"
}
notepad "$root\.env"
```

Edit [examples/request.json](examples/request.json) to specify directions, cities, dates and preferences. Only `directions` is required. You can also set remote-work and organization filters. The model plans queries and reviews evidence, with at most one follow-up search within the original budget.

```powershell
& $py -m internship_catcher search examples/request.json --text-only
```

- Both `search` and `collect` return JSON and leave Excel untouched. Use `search -` to read UTF-8 JSON from standard input.
- `search`, `chat` and `update-once` default to text only. To include images, first check that the model supports them and that you are comfortable sending image URLs. Replace `--text-only` with `--with-images`. Set `CATCHER_INCLUDE_IMAGES=true` to change the default. CLI flags take precedence. `collect` always returns text and metadata only.

<a name="track"></a>

## Turn a one-time search into a tracker

Keep the same Beijing research criteria. After configuring the model and signing in, start a chat with `--no-catch-up` to skip any overdue refresh on startup.

```powershell
& $py -m internship_catcher chat --no-catch-up
```

| Ask in the terminal | What happens |
| --- | --- |
| Remember this for future searches. Find LLM research internships in Beijing from the past 14 days. Prioritize teams that support publishing. | Saves the criteria for later updates. Say “this time only” for a temporary change. |
| Search with my current criteria and update the tracker. | Searches, deduplicates and updates Excel, then reports new and updated counts. |
| Which saved jobs explicitly support publishing? Include links. | Answers from the existing workbook without searching Xiaohongshu again. |

The default workbook is `Internship_Inform.xlsx` on your desktop. Override its path with `EXCEL_PATH`. Ten columns cover match, role and direction, publication and check dates, organization, location and remote work, publication opportunities, application channels, summary, source and personal notes. Updates sort by publication date and preserve notes such as “applied”.

Type `exit` to leave chat. Run the following commands as needed to refresh once using saved criteria, check status or preview the schedule.

```powershell
& $py -m internship_catcher update-once
& $py -m internship_catcher status
& $py -m internship_catcher schedule-preview
```

After checking the schedule, run `& $py -m internship_catcher schedule-install` to register or update the Windows task `Internship_Catcher_Daily`. By default it runs `update-once --unattended` every other day at 13:00 Beijing time. Keep your session active. Unattended runs cannot wait for a QR scan.

<a name="integrate"></a>

## Integrate

**In a Python application.** Run this example in the environment selected by `$py`. It collects text first. Only calling `screen_jobs()` uses the built-in model.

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

**Across agent processes.** The [BUPT ACPs guide](docs/acps.md) covers capability registration, ADP discovery and AIP delegation. The host chooses `internship.collect` for posts or `internship.search` for screened jobs and evidence. The separate local FlowCalendar integration previews results in chat and waits for a click before saving a document or adding a to-do. The calendar UI lives outside this repository.

```powershell
& $py -m pip install -r requirements-acps.txt
& $py examples/acps_demo.py
```

This example runs a local leader, directory and partner with fictional posts and temporary certificates. It exercises mutual TLS and real task exchange.

<details>
<summary>Develop and test from source</summary>

```powershell
python -m venv .venv
$dev = ".\.venv\Scripts\python.exe"
& $dev -m pip install -r requirements.lock.txt
& $dev -m pip install --no-deps -e .
& $dev -m pytest -q
```

To include protocol tests, install `requirements-acps.txt` in the development environment and rerun pytest. Editable installs use the repository root for configuration by default.

</details>

## Troubleshooting and data handling

| Symptom | What to do |
| --- | --- |
| Empty or incomplete results | Check `warnings` and `details_used`. Verify unknown dates, missing text and image-only details at the source. |
| JSON command exits with 2, 4 or 5 | For 2, check arguments and JSON. For 4, rerun `login`. For 5, pause collection and follow the platform prompts in a regular browser. `doctor` does not verify login. |
| Workbook locked and status is `pending` | Close Excel and rerun `update-once`. The pending write is retried first. |

- Standard installs and the Skill use `~/.internship-catcher` by default. Override it with `INTERNSHIP_CATCHER_HOME`. Runtime data lives under `.data/`. Use the same directory to share settings and login state.
- The Skill shares post text with the host agent. Built-in review sends relevant criteria and posts to your model provider. Workbook Q&A sends records that may include personal notes. Access only authorized content and follow platform rules. Keep credentials, session data, raw posts and private workbooks out of version control.
- [MIT license](LICENSE) · Optional ACPs SDK under [MulanPSL-2.0](https://github.com/AIP-PUB/ACPs-community/blob/a0bb0b510823a90f0fec3758b84b3347eae7ab0e/acps-sdk/LICENSE) · [Report an issue](https://github.com/dymm9977/Internship_Catcher/issues)
