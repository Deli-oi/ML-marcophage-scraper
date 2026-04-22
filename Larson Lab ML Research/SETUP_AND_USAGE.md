# Macrophage Image Scraper — Setup & Usage Guide

## What This Tool Does

This tool automatically mines scientific literature to build a labeled image database for machine learning research. It:

1. Searches PubMed Central, Europe PMC, and Springer Nature for papers on macrophage microscopy
2. Downloads open-access article packages and extracts figure images
3. Reads figure captions and automatically tags each image with structured metadata (macrophage type, treatment, microscopy method, tissue source, etc.)
4. Stores everything in a local database (`macrophages.db`) ready for ML training pipelines

No AI service or paid API is required. All metadata extraction is done locally using rule-based text parsing.

---

## What You Need to Install

### 1. Python 3.10 or newer

Download from: https://www.python.org/downloads/

During installation, check **"Add Python to PATH"**.

Verify it worked by opening a terminal and running:
```
python --version
```

### 2. Python packages

Open a terminal, navigate to the `macrophage_scraper` folder, and run:
```
pip install -r requirements.txt
```

### 3. Chromium browser (for web scraping)

After installing packages, run:
```
playwright install chromium
```

This downloads a headless browser used to retrieve figures from publisher websites.

---

## Free API Keys Required

The tool uses two free academic data services. You need to register for keys before running.

### NCBI API Key (for PubMed Central access)
- Register at: https://www.ncbi.nlm.nih.gov/account/
- After logging in, go to **Account Settings** → scroll to **API Key Management** → click **Create an API Key**
- Copy the key

### Springer Nature API Key (for Springer journal articles)
- Register at: https://dev.springernature.com/
- Click **Sign Up**, create an account, then go to **Apps** → **Register a new App**
- Copy the API key shown

> Both services are completely free. No credit card required.

---

## One-Time Configuration

1. In the `macrophage_scraper` folder, find the file `.env.example`
2. Make a copy of it and rename the copy to `.env`
3. Open `.env` in any text editor and fill in your keys:

```
NCBI_API_KEY=paste_your_ncbi_key_here
NCBI_EMAIL=your_email@rpi.edu

SPRINGER_API_KEY=paste_your_springer_key_here
```

Save and close the file.

---

## Running the Tool

Open a terminal and navigate into the `macrophage_scraper` folder:

```
cd path\to\macrophage_scraper
```

### Quick test (recommended first run)

Fetches only the 4 benchmark articles specified in the project brief — fast, good for verifying everything works:

```
python pipeline.py --brief-only
```

### Limited run (good for development)

Fetches and processes the first 50 papers found:

```
python pipeline.py --limit 50
```

### Full run

Searches all sources and processes everything (will take significant time depending on network speed):

```
python pipeline.py
```

### Re-run metadata extraction only

If images are already downloaded and you just want to re-extract metadata without re-downloading:

```
python pipeline.py --metadata-only
```

---

## What Gets Created

After a run, the `macrophage_scraper/data/` folder will contain:

| Path | Contents |
|---|---|
| `data/macrophages.db` | SQLite database with all papers, images, and metadata |
| `data/images/` | Extracted figure image files, organized by article ID |
| `data/raw/` | Downloaded article packages (can be deleted to free space after a run) |
| `data/scraper.log` | Full log of everything the pipeline did |

---

## Verifying the Output

After a run, check that data was collected:

```
python -c "
import sqlite3
conn = sqlite3.connect('data/macrophages.db')
print('Papers:', conn.execute('SELECT COUNT(*) FROM papers').fetchone()[0])
print('Images:', conn.execute('SELECT COUNT(*) FROM images').fetchone()[0])
print('Tagged:', conn.execute('SELECT COUNT(*) FROM macrophage_metadata WHERE is_macrophage_image=1').fetchone()[0])
"
```

---

## Troubleshooting

**`ModuleNotFoundError`** — Run `pip install -r requirements.txt` again from inside the `macrophage_scraper` folder.

**`playwright._impl._errors.Error`** — Run `playwright install chromium` to install the browser.

**Empty results / 0 papers found** — Check that your `.env` file exists and the API keys are filled in (no quotes, no extra spaces around the `=`).

**Network timeouts** — The tool retries automatically up to 4 times. If you're on a slow connection, this is normal. Let it run.

---

## Summary of Dependencies

| Requirement | Version | Cost | Purpose |
|---|---|---|---|
| Python | 3.10+ | Free | Runtime |
| pip packages (requirements.txt) | — | Free | All libraries |
| Chromium (via Playwright) | Latest | Free | Web scraping |
| NCBI API key | — | Free | PubMed Central access |
| Springer API key | — | Free | Springer journal articles |
