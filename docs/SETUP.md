# Setup guide

From zero to your first extraction in about ten minutes. Each step says what you should see, so you know it worked before moving on.

## 1. What you need

- Windows, macOS or Linux.
- Python 3.10 or newer. Check with `python --version` (on macOS/Linux it may be `python3`).
- A Figma account that can open the file you want to map. View access is enough.

## 2. Get the code

```bash
git clone https://github.com/ZZtopBR/figma-mapper
cd figma-mapper
```

No git? Use **Code > Download ZIP** on the GitHub page and unzip it.

## 3. Install

A virtual environment keeps the app's packages apart from the rest of your machine.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

You should see PyQt6 and httpx installed with no red errors. Check it with the tests (they need no token):

```bash
python -m unittest discover -s tests
```

Expected: `Ran 7 tests ... OK`.

## 4. Create a Figma token

1. In Figma, open **Settings > Security > Personal access tokens**.
2. Click **Generate new token**, give it a name (for example `figma-mapper`) and an expiry.
3. Give it **read-only** access to **file content**. The app never writes to Figma.
4. Copy the token now (it starts with `figd_`). Figma shows it only once.

Treat the token like a password. The app saves it in `mapper_config.json` next to the code; that file is in `.gitignore`, so it is not committed.

## 5. First run

```bash
python mapper.py
```

The interface is in Portuguese. Here is what each part means:

| On screen | Meaning |
|---|---|
| Arquivo | File: token and file URL |
| Token Pessoal Figma, Mostrar, Validar | Personal token, show, validate |
| URL do Arquivo Figma, Carregar | Figma file URL, load |
| Paginas, Selecionar Tudo, Desmarcar Tudo, EXTRAIR | Pages, select all, clear all, extract |
| Extracao, Exportar screenshots das telas, Abrir Pasta | Extraction, export screen images, open folder |
| Historico, Comparar Selecionados | History, compare selected |

Then:

![File tab](screen_file.png)

1. **Arquivo**: paste the token and click **Validar**. You should see *Conectado como* followed by your Figma handle.
2. Paste the file URL (`https://www.figma.com/design/...`) and click **Carregar**. The first load downloads the whole file and may take a while on big files; later loads use the local cache unless the file changed.
3. **Paginas**: tick the pages you want. The bottom line shows the page count, the frame count and a time estimate. Click **EXTRAIR**.
4. **Extracao**: one progress bar per page. **Exportar screenshots das telas** (on by default) also saves a PNG of every screen. When it ends, **Abrir Pasta** opens the output folder.

![Pages](screen_pages.png)

## 6. What you get

```
Figma_Mapper_Output/
  <file>_<date>/
    _manifest.json
    <page>.json
    <page>_screens/*.png
```

See the README for what each key of the page JSON holds.

## 7. Compare two runs

Extract the same file again after the design changes. In **Historico**, Ctrl+click two extractions and click **Comparar Selecionados**: you get the screens, texts and links added, removed or changed.

![History](screen_history.png)

## 8. Link pages to your spec (optional)

If your functional spec has numbered sections, tell the app which sections each Figma page covers. Close the app, open `mapper_config.json` and add:

```json
"spec_mapping": {
  "Sign-up": {"primary": ["2.1", "2.2"], "secondary": ["5.3"]},
  "Checkout": {"primary": ["4.1"], "secondary": []}
}
```

A page whose name contains `Sign-up` will carry those numbers in `rtm_context.spec_mapping`. `mapper_config.example.json` has the full shape.

## 9. Hand it to an AI

Give the AI three things: the page JSON, the screen PNGs of that page and the spec sections listed in `spec_mapping`. A prompt that works:

> Compare this Figma page with the spec sections attached. Follow `rtm_context.analysis_instructions` in the JSON and grade each gap with its severity scale. List the gaps as a table: screen, what the spec says, what the design shows, severity.

## 10. Settings by environment variable (optional)

| Variable | What it does |
|---|---|
| `FIGMA_TOKEN` | Token to use when none is saved in the app |
| `FIGMA_MAPPER_HOME` | Folder for the config, cache, log and extractions (default: next to the code, or next to the .exe) |

## 11. Build a Windows .exe (optional)

```bash
pip install pyinstaller
pyinstaller FigmaMapper.spec
```

The app lands in `dist/FigmaMapper.exe`. Put it in its own folder: the config, cache and extractions are created next to it.

## 12. When something goes wrong

| What you see | What to do |
|---|---|
| *Falha:* followed by 403 or Forbidden when validating | The token is wrong, expired or lacks file read access. Create a new one (step 4). |
| *Erro:* followed by 404 or Not Found when loading | Your account cannot open that file, or the URL is incomplete. Open it in the browser with the same account. |
| *URL invalida* | Paste the full link from the browser bar (`figma.com/design/...` or `figma.com/file/...`). |
| Extraction slows down | The app keeps under 30 requests a minute and waits when Figma asks it to. Big files take longer; it is not stuck. |
| Window does not open on Linux | Install your distribution's Qt/XCB libraries (on Ubuntu: `sudo apt install libxcb-cursor0`). |
| Anything else | Read `figma_mapper.log` next to the app; every step and error is written there. |

To rebuild the screenshots in this guide from sample data: `python docs/make_screenshots.py`.
