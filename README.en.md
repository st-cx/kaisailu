# Kaisailu · 开赛路

[简体中文](./README.md) | **English**

**You have six hours this week. Which competition could you enter with a project you already have?** Kaisailu helps university students compare the current rules, campus deadlines and submission requirements against their free time. Pick a competition and it schedules the work over the next seven days.

**[Download for Windows x64](https://github.com/st-cx/kaisailu/releases/latest)** · [User guide (Chinese)](使用说明.md) · [Noncommercial license](LICENSE) · [Third-party notices](NOTICE)

Windows 10 / 11 x64 · No cloud account required · AI off by default · Search and project matching run locally

![Comparing entry requirements, existing projects and submission materials in the Folio theme](docs/compare.png)

> Screenshots use a demo profile. With a new profile, Kaisailu checks the sources before showing confirmed opportunities. Your university or the organizer decides eligibility. You handle registration and submission yourself.

## Start by comparing two competitions

1. **Install the app.** Download the installer or ZIP from Releases above. The packages have no Authenticode signature, so check the SHA-256 checksum. Run the installer or extract the entire ZIP and open `Kaisailu\开赛路.exe`. Both packages include Python and use a browser installed on your PC for the app window.
2. **Set up your profile.** Open **Settings → Competition profile** (设置 → 参赛档案). Choose your university, degree level, year of study, major and interests. Enter your weekly hours, available time slots and exam weeks. Leave any details you're unsure of blank.
3. **Compare two or three entries.** Open **Competition library → Compare competitions** (赛事库 → 对比赛事) and select your candidates. Press **Ctrl + K** to find competitions, projects or pages. Use the arrow keys to select a result, Enter to open it and Esc to go back. On narrow screens, jump directly to a comparison row.
4. **Look for a match from your portfolio.** In **Projects** (项目库), enter a summary or preview a local JSON catalog and select projects to import. Expand a project to see matching competitions and suggested changes.
5. **Add a competition to your plan** (加入备赛). Choose a reference project and set your own milestones, including any departmental deadline. In **My preparation** (我的备赛), review the next seven days of work and use scoring rubrics and public entries from past years to plan practice. Export your schedule as an ICS calendar file.

### What to check first

| Question | Where to look | Details worth checking |
| --- | --- | --- |
| Can I enter? | Eligibility and source notices (参赛判断、通知与依据) | Check whether the notice covers campus selection, a regional or national round, or a call for entries. Confirm team size, faculty advisor requirements, fees, deadline time zone and any earlier campus deadline. |
| Can I reuse my work? | Projects and scoring (项目库、作品与评分) | Photography competitions require photos. Software contests may require new work. Use old code only for practice in algorithm competitions. Check restrictions on shortlisting, attribution, permissions and prior entries separately. |
| Can I prepare for both? | Comparison and schedule (对比赛事、我的备赛) | If you have six hours free, both entries show the same six hours. Once you add both to your plan, their tasks share those hours. |

![Upcoming tasks on the home screen with a demo profile](docs/preview.png)

<details>
<summary>Preview the Folio theme and customize cover images</summary>

![Demo profile in the Folio theme](docs/folio.png)

Use the sun and moon icons in the upper right to switch between Darkroom (暗房) and Folio (画报). Choose competition covers under **Settings → Appearance** (设置 → 外观). The app saves only a local preview. See the [design notes (Chinese)](docs/设计参考.md).

</details>

## When an entry needs verification or the rules change

**Read the notice before changing your plan.** The home screen uses the rules for the current edition and your own eligibility checks to assess whether you can register. A working page might contain only last year's results, a request for problem proposals or a sign-in screen. If a source fails verification, rules conflict or more than 30 hours have passed since the last check, earlier findings are kept for planning only. When the notice gives only a date, automatic recommendations stop at the start of that day.

- **Missing notice.** Some tracks have dedicated checks, but the catalog cannot cover every university or competition. Add public sources or import TXT, Markdown, PDF or DOCX files you have permission to use. Scans, complex tables and dynamic pages may need extra text. Manually confirmed campus notices have a separate label.
- **Updated rules.** In the original notice, select **Import new version** (导入新版). Compare the exact wording, then review affected eligibility criteria and tasks before changing plans. Calendar exports are snapshots. Check earlier events after a rule change.
- **Background checks.** Filter **Sources** (信息来源) by the latest result and open **Run history** (执行记录) for 24-hour statistics. Kaisailu records job runs, page retrieval, notice extraction, verification of the current rules and personal eligibility checks separately. Run counts include retries and requests for full text, so they cannot tell you how many competitions were added. **Review history** (历史复核) keeps past findings about eligibility, categories and dates.

### Choose your reminders

You'll receive at most one new recommendation per day, after the app checks the current rules, finds a matching project and confirms you have enough time. You won't receive duplicate recommendations for the same round of the same edition. Once you add an event to your plan, reminders focus on tasks and rule changes. Earlier assessments expire when the source becomes unavailable or registration closes. Record outcomes such as running out of time, submitting an entry or making the shortlist to improve future rankings.

**Mark all as read** (全部已读) leaves snoozed reminders in place. You can turn off recommendations, new announcements and desktop notifications separately, or change quiet hours. Closing the window leaves the app in the system tray. Quitting from the tray pauses collection and notifications. Launch at sign-in is off by default.

## Local data and optional AI

- **Profile folder.** Data lives in `%LOCALAPPDATA%\Kaisailu\数据` under your Windows account. For an independent profile, put an empty `portable.ini` in a writable application folder before the first launch.
- **Network access.** The app listens only on the IPv4 loopback address. A low-priority background process checks public sources with caching, retry backoff and traffic limits. It defers routine checks on battery power, during full-screen activity or when CPU usage is high.
- **Model settings.** AI is off on a fresh installation. Configure an endpoint compatible with Responses or Chat Completions and choose separate routes for discovery, extraction and analysis. Magpie users can create `group/kaisailu` on the gateway and manage group membership and priority in Magpie.
- **What may leave your device.** With AI enabled, the gateway may forward selected public sources, questions you enter and materials you approve for a single request to third parties. Check the costs and where the data goes. Models cannot decide your eligibility, change a registration deadline or submit an entry for you.
- **Before sharing.** Windows DPAPI protects API keys you enter. Treat other data, backups, notifications and exported calendars as private files. Share a clean release package.

## Run from source

Use Windows x64, CPython 3.13 and PowerShell. Building the installer also requires the system's .NET Framework 4.x C# compiler. Release builds use Python 3.13.6. See [requirements.txt](requirements.txt) for dependency versions.

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests
.\.venv\Scripts\python.exe -B -X utf8 app/desktop.py --dev --data var/dev --port 18821
~~~

For an isolated check, use a fresh profile directory and append `--offline --no-notify --no-tray --background` to the launch command. In development mode, open the selected port in a local browser. Tests use sample competitions and simulated model responses. They require no accounts and incur no model charges.

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 tools/build.py release130 --package
~~~

Use a new directory name in English for each build. The build script packages allowed file types from the app, public data, runtime libraries and licenses in `交付`. Keep the full project folder and personal profiles out of release archives.

<details>
<summary>Reproduce the UI tests</summary>

These optional checks require Chrome and Node.js with Playwright installed. Run the following command from the repository root with a fresh test profile directory. The script rejects existing directories. It uses a historical date within the test process to reproduce past registration windows, listens only on the local machine and disables external data collection, the tray icon and notifications.

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 qa/seed_ui.py var/test-ui-01 --serve
~~~

In a second terminal, set the test URL and run the two scripts below. If Playwright is installed elsewhere, set `KSL_PLAYWRIGHT` to the path of that module. The scripts check both themes, covers, eligibility self-checks, competition comparisons, keyboard navigation, form drafts, filters and snoozed reminders. Press Ctrl + C in the first terminal when the checks finish. Use a different directory for the next run.

~~~powershell
$env:KSL_URL='http://127.0.0.1:18768'
node qa/appearance.cjs
node qa/workspace.cjs
~~~

</details>

<details>
<summary>Code map</summary>

| Module | Responsibilities |
| --- | --- |
| `app/intake.py`, `app/adapters/` | Parse notices, verify sources for each edition and track changes |
| `app/core/` | Check eligibility, identify questions to confirm, match projects, schedule rounds and compare rules |
| `app/board.py`, `app/portfolio.py` | Rank recommendations, summarize projects and budget time |
| `app/supervisor.py`, `app/analysis_queue.py` | Manage background jobs, resource limits, reminders and model quotas |
| `app/appearance.py`, `app/web/album.js` | Store theme preferences and process and validate local previews |
| `app/web/`, `native/` | Provide the interface, Windows launcher and installer |
| `app/resources/`, `tests/` | Index public data, record earlier source reviews and run offline tests |

</details>

When reporting a problem, include a public link to the announcement, the competition track and the expected and actual assessments. Keep screenshots with identifying details, databases, API keys, résumés and original work out of public issues.

## License

The original code and interface are available under the [PolyForm Noncommercial License 1.0.0](LICENSE). Noncommercial use, modification and redistribution are subject to the license and [NOTICE](NOTICE). Commercial use of the original software requires separate permission.

Third-party libraries, works, competition names, announcements and websites retain their respective rights and terms. This project is independent of universities and competition organizers and has no authorization from them.
