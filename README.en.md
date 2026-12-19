# Internship Catcher

[简体中文](README.md) · **English**

Find internships in Xiaohongshu (RedNote) posts and keep the source link, matching rationale, and evidence for each role. By default, the assistant reads titles and body text only. Use your own agent to review posts, or let the built-in model screen roles and maintain an Excel tracker.

| Goal | Entry point | DeepSeek key |
| --- | --- | --- |
| Preview the output | [Offline example](examples/offline_search.py) | No |
| Collect posts for your own agent to review | `collect` or the [Agent Skill](skills/internship-catcher/SKILL.md) | No |
| Screen roles and extract evidence | `search` or the Python SDK | Yes |
| Chat, maintain Excel, or schedule updates | `chat`, `update-once` | Yes |
| Delegate tasks from another agent | [ACPs integration](docs/acps.md) | Depends on the capability |

## Quick start

These commands use Windows PowerShell, Git, and Python 3.12. Run them in the same terminal. The offline example uses fictional posts and fixed model responses. No account, browser, or API key is required.

```powershell
git clone https://github.com/dymm9977/Internship_Catcher.git
Set-Location Internship_Catcher
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.lock.txt
& $python -m pip install --no-deps -e .
& $python examples/offline_search.py
```

The JSON output includes a fictional pretraining internship in `records`. Look at `evidence` to see why it matched. Check `warnings` for posts that could not be retrieved or reviewed.

## Search live posts

Install Chrome and scan the QR code with your Xiaohongshu account. This example searches for LLM internships in Beijing posted in the last 14 days. It opens up to five posts. The resulting `notes` are unreviewed and may contain fewer than five entries.

```powershell
& $python -m internship_catcher doctor
& $python -m internship_catcher login
& $python -m internship_catcher collect "北京 大模型实习" --days 14 --limit 5
```

`doctor` checks local configuration only. If the platform requests verification, pause collection and follow its instructions in a regular browser. Access only content you are allowed to view and follow platform rules.

### Built-in review

Copy [`.env.example`](.env.example) to `.env` and set `DEEPSEEK_API_KEY` locally. Edit the directions, locations, and preferences in the [sample request](examples/request.json). Choose the first command for the default settings or the second to include images.

```powershell
& $python -m internship_catcher search examples/request.json
& $python -m internship_catcher search examples/request.json --with-images
```

Text-only review sends no images or image URLs to the model. It may miss details that appear only in images. Use `--text-only` to force text review, or set `CATCHER_INCLUDE_IMAGES=true` in `.env` to enable images by default. Command-line flags take precedence. The `collect` command always returns text and source metadata only.

### Codex Skill

Run these commands from the repository root. The Skill uses a separate Python environment and downloads dependencies during setup. The copy step preserves an existing Skill with the same name.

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

Try this prompt in Codex.

> Use $internship-catcher to find LLM research internships in Beijing posted in the last two weeks. Prioritize roles that support publication, cite the original posts, explain each match, and list uncertain leads separately.

### Python SDK

```python
from internship_catcher import InternshipClient, SearchRequest

client = InternshipClient()
request = SearchRequest(directions=["大模型预训练"], locations=["北京"], days=14)
result = client.search(request, include_images=False)
for job in result.records:
    print(job.match_status, job.organization, job.position, job.source_url)
print(result.warnings)
```

`search()` returns structured records synchronously without reading or writing Excel. Export them with `result.model_dump_json()`. Only `directions` is required. The sample uses Chinese search terms because most source posts are in Chinese. Check the original post for uncertain dates and locations.

### Local Excel tracker

Run `& $python -m internship_catcher chat --no-catch-up` and tell the assistant which search criteria to remember. Use `update-once` to update the workbook and `status` to check the last run. The default file is `Internship_Inform.xlsx` on your desktop. Override it with `EXCEL_PATH`. Updates preserve personal notes. If the file is locked, the assistant queues the changes. Close the workbook and run the update again.

On Windows, check `schedule-preview` before running `schedule-install`. Starting `chat` without the flag can trigger an overdue update.

## ACPs and testing

The demo runs a client, a discovery service, and the internship agent in separate processes. It uses real mutual TLS and fictional data. To run just the core tests, skip the first two commands.

```powershell
& $python -m pip install -r requirements-acps.txt
& $python examples/acps_demo.py
& $python -m pytest -q
```

Use `internship.collect` for raw text and `internship.search` for screened roles with evidence. See the [local deployment guide](docs/acps.md) (Chinese) for protocol details and limitations.

## Data and licensing

- Runtime state lives in `.data/`. Editable installs use the project root. Regular installs and the Skill use `~/.internship-catcher`. Set `INTERNSHIP_CATCHER_HOME` to change this location.
- Live review sends search criteria and post text to your configured model provider. In text mode, the Skill passes content to its host agent. Remove personal contact details before sharing results. Keep keys, browser profiles, QR codes, and personal workbooks out of Git.
- This project uses the [MIT License](LICENSE). The optional BUPT ACPs SDK uses [MulanPSL-2.0](https://github.com/AIP-PUB/ACPs-community/blob/a0bb0b510823a90f0fec3758b84b3347eae7ab0e/acps-sdk/LICENSE).
