# Figma Mapper

![tests](https://github.com/ZZtopBR/figma-mapper/actions/workflows/tests.yml/badge.svg)

A desktop app (Python + PyQt6) that reads a Figma file through the Figma REST API and turns every page into a structured JSON: screens, texts, prototype links and components. The JSON is made for an AI (or a person) to check the design against a written spec, screen by screen.

Part of the [TrustForge Solutions](https://github.com/ZZtopBR) toolkit.

**New here? Follow the [setup guide](docs/SETUP.md)**: install, Figma token, first extraction and troubleshooting, step by step.

![Figma Mapper with a real 35-page Figma file loaded, picking the screen-flow pages](docs/screen_pages_real.png)

## Why

Handoff tools (Figma Dev Mode, Zeplin) show developers what to build. Requirement tools (Jira, Azure DevOps) track the tasks. Neither kind checks the gap between **what the UX team drew** and **what the approved spec says**; on most projects someone does it by eye, if at all.

Figma Mapper does the dull part: it pulls the whole file, finds the screens, lists every text with what it probably is (button, label, placeholder, validation message...), maps the navigation between screens and writes it all in one JSON per page. The JSON also carries a short brief (`rtm_context`) telling the reader what to compare and how to grade each gap, so you can hand it to an AI together with the spec.

Its sister tool, [Checkpoint App](https://github.com/ZZtopBR/checkpoint-app), plans the build from the same spec: cards and dependencies on Monday, dates recalculated at each sync.

## A real run

Built for a mobile-app project. One extraction of the 12 screen-flow pages of its Figma file pulled **45,217 frames, 23,272 texts, 1,472 prototype links and 24,380 component instances**. The sign-up page alone: 83 screens, 953 texts (147 buttons, 239 placeholders, 16 validation messages) and 120 links.

![Four of the 83 sign-up screens, exported by Figma Mapper](docs/real_screens.png)

The JSON for those four screens is in [`docs/example/signup_page_excerpt.json`](docs/example/signup_page_excerpt.json), with the PNGs next to it.

**What it caught:** on the first comparison with the spec, the design's field for sexual orientation had 6 options and the spec had 3. The UX team had used a stakeholder's spreadsheet instead of the approved spec. Without the cross-check, the mismatch would have reached production.

## What it does

- **Reads the file** by URL or file key, with a personal access token. The full tree is cached in `_cache/`; on the next run a light version check decides whether to download again.
- **Finds the screens**: frames 340 to 450 px wide and at least 680 px tall (Android and iPhone sizes, scrollable screens included).
- **Classifies every text**: `NAVIGATION`, `BUTTON`, `LABEL`, `PLACEHOLDER`, `VALIDATION` or `TEXT`, from font size and weight, opacity, colour and the names of the parent layers. Common boilerplate (terms of use, back, skip) is flagged.
- **Maps the prototype flow**: every navigate, overlay, swap and scroll-to interaction, with its trigger and transition.
- **Lists the component instances** used on each page.
- **Exports a PNG of each screen** (optional) into `<page>_screens/` and links each image from the JSON.
- **Compares two extractions** (History tab): screens, texts and links added, removed or changed between two runs.

## Output

One folder per extraction, inside `Figma_Mapper_Output/`:

```
<file>_<date>/
  _manifest.json          totals for the whole file
  Sign-up.json            one JSON per page
  Sign-up_screens/        one PNG per screen (when screen export is on)
```

Each page JSON has (see the [real excerpt](docs/example/signup_page_excerpt.json)):

| Key | What it holds |
|---|---|
| `file`, `page`, `extraction` | Figma file key, name and version; page name and counts; extraction time |
| `rtm_context` | The brief for the reviewer: purpose, the spec sections for this page (`spec_mapping`), what to compare, a CRITICAL / HIGH / MEDIUM / LOW scale, the screen list and the field inventory |
| `texts`, `texts_by_screen` | Every text with its class, style and position |
| `connections_map` | Prototype links per frame |
| `frames`, `components` | Frame tree and component instances |
| `summary` | Counts, including texts per class |

### Linking pages to your spec

Add a `spec_mapping` table to `mapper_config.json` (see `mapper_config.example.json`). Each page whose name contains a key gets that entry in `rtm_context.spec_mapping`:

```json
"spec_mapping": {
  "Sign-up": {"primary": ["2.1", "2.2"], "secondary": ["5.3"]}
}
```

Without the table the field is empty and everything else works the same.

## Run it

Python 3.10 or newer.

```bash
git clone https://github.com/ZZtopBR/figma-mapper
cd figma-mapper
pip install -r requirements.txt
python mapper.py
```

Paste your Figma personal access token in the app (Figma: Settings > Security > Personal access tokens), or set it before starting:

```bash
export FIGMA_TOKEN=...        # Windows PowerShell: $env:FIGMA_TOKEN="..."
```

The token, the cache and the extractions stay next to the app (or in `FIGMA_MAPPER_HOME` if you set it). `.gitignore` keeps them out of git.

The interface is in Portuguese; the JSON output is in English. The [setup guide](docs/SETUP.md) has a table with what each screen label means.

![History tab: comparing two extractions](docs/screen_history.png)

### Windows executable

```bash
pip install pyinstaller
pyinstaller FigmaMapper.spec
```

The single-file app lands in `dist/FigmaMapper.exe`.

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests use a hand-made Figma tree, so they need no token and no network.

## License

MIT
