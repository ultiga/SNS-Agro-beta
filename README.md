# SNS Agro — Real-Time Monthly Overall & Payroll Dashboard (Dark Mode)

A zero-dependency, **Dark Mode**, real-time web dashboard that runs **live on GitHub Pages** or locally on **macOS, Linux, and Windows**, syncing with Google Sheets to generate **Summary #1: Monthly Overall Report** and **Summary #2: Monthly Payroll Report**.

**Live Site (GitHub Pages):** https://ultiga.github.io/SNS-Agro-beta/

## Features

- **Sleek Dark Mode Theme**
  - High-contrast dark slate & emerald interface with legible SVG charts, glowing live-sync indicators, dark slide-over transaction drawers, dark worker payslip previews, and automatic ink-friendly print styling.
- **Real-Time Google Sheets Sync (Cloud & Local)**
  - **GitHub Pages (Live Cloud):** Connect your private Google Sheets securely via the bundled **Google Apps Script bridge** (`apps-script/Code.gs`) or link-shared sheets directly in the **Data Source** modal (settings stay in your browser's `localStorage` and are never committed to GitHub).
  - **Local Server (`server.py` / `server.ps1`):** Polls all three Google Sheets in parallel via the authenticated `gsheets` CLI.
  - Detects any added row, edited quantity, or updated unit price/cash flow via SHA-256 snapshot hashing and refreshes automatically (`10s`, `15s`, `30s`, `60s`, or `Paused`) plus instant **Sync Now**.
- **Summary #1 — Monthly Overall Report (`Job Type.gsheet` rates)**
  - Lists every job type from `Job Type.gsheet` with **Cash Flow `In` = Positive (`+`)** and **`Out` = Negative (`−`)**.
  - Interactive Month Filter pills (`All Months` or any active month) + **Monthly Overall Matrix** across all months with **Amount (RM)** / **Quantity** toggle and Grand Total.
  - Monthly Inflow vs Outflow SVG charts, clickable job-type transaction drill-down drawer, and CSV export.
- **Summary #2 — Monthly Payroll Report (`Upah.gsheet` rates)**
  - Aggregates worker earnings (`In = +`) and advances/deductions (`Out = −`) by worker name using live rates from `Upah.gsheet`.
  - Automatically merges case differences in worker names (e.g. `Sendy bin nor azlisha` → `Sendy Bin Nor Azlisha`).
  - Separates company/non-worker entries (`SNS Agro`) out of Worker Payroll totals into a dedicated **Company / Non-Worker Entries** card for 100% reconciliation.
  - Expandable per-worker job breakdown, printable individual **Worker Payslip**, **Monthly Payroll Matrix** (`Net Payable` / `Earnings (+)` / `Deductions (−)`), and CSV export.
- **Live Entries & Rate Cards**
  - Inspect live `Job Type` and `Upah` rate cards side by side and search/export the full live ledger with both Overall and Payroll amounts calculated per row.

## Option A: Connect Live Sheets on GitHub Pages (Private & Real-Time)

1. Open **https://ultiga.github.io/SNS-Agro-beta/** (shows a safe Demo Preview until connected).
2. Open [script.google.com](https://script.google.com) → **New project**, paste the contents of `apps-script/Code.gs`, and fill in your 3 Google Spreadsheet IDs (plus an optional `ACCESS_KEY`).
3. Click **Deploy → New deployment → Web app**:
   - **Execute as:** `Me`
   - **Who has access:** `Anyone`
4. Copy the Web App URL (`https://script.google.com/macros/s/.../exec`), click **Data Source** in the live dashboard, paste the URL, and click **Save & Connect**.
   - Your 3 Google Sheets remain **100% private**, and your Web App URL is saved only in your browser's `localStorage`.

## Option B: Run Locally (macOS, Linux, Windows)

### Prerequisites
- **macOS / Linux:** Built-in **Python 3** (no `pip` packages required).
- **Windows 10 / 11:** Built-in **Windows PowerShell 5.1 & .NET Framework** (or Python 3).
- Authenticated **`gsheets` CLI** installed (on `PATH`, at `~/.gemini/antigravity/bin/gsheets`, or via `GSHEETS_CLI`).

### Quick Start
1. **Clone this repository** and copy the template config:
   ```bash
   cp config.example.json config.json
   ```
   *(Windows PowerShell: `Copy-Item config.example.json config.json`)*
2. **Edit `config.json`** with your Google Spreadsheet IDs (`config.json` is listed in `.gitignore` so private IDs are never committed):
   ```json
   {
     "port": 8765,
     "pollIntervalSeconds": 15,
     "spreadsheets": {
       "completedEntries": { "id": "<SPREADSHEET_ID>", "name": "Completed Jom Entry", "range": "Sheet1!A1:H" },
       "jobTypes":         { "id": "<SPREADSHEET_ID>", "name": "Job Type",            "range": "Sheet1!A1:D" },
       "upah":             { "id": "<SPREADSHEET_ID>", "name": "Upah",                "range": "Sheet1!A1:D" }
     }
   }
   ```
3. **Launch the dashboard:**
   - **macOS / Linux:** Double-click **`Start-Dashboard.command`** or run `python3 server.py --open-browser`
   - **Windows:** Double-click **`Start-Dashboard.bat`** or run `powershell -NoProfile -ExecutionPolicy Bypass -File ".\server.ps1" -OpenBrowser`
4. Open **http://127.0.0.1:8765/** in your browser.

## Expected Google Sheet Schemas

### 1. `Completed Jom Entry` (`Sheet1!A1:H`)
| Col | Header | Example |
|---|---|---|
| A | `Bank account` | `account@example.com` |
| B | `Entry Date and time` | `2026-10-10 19:27:24` |
| C | `Job complete date` | `2026-10-10` |
| D | `Job Type` | `Cop Buah` |
| E | `Quantity` | `2.14` |
| F | `Unit` | `Ton` |
| G | `Job Done By` | `Worker Name` |
| H | `Remark` | *(Optional)* |

### 2. `Job Type` (`Sheet1!A1:D`) & `Upah` (`Sheet1!A1:D`)
| Col | Header | Example |
|---|---|---|
| A | `Job Type` | `Cop Buah` |
| B | `Unit` | `Ton` |
| C | `Unit Price` | `15.00` or `RM15.00` |
| D | `Cash Flow` / `Cashflow` | `In` (positive `+`) or `Out` (negative `−`) |

## Project Structure

```text
.
├── .github/workflows/
│   └── deploy-pages.yml    # Automatic GitHub Pages deployment of public/
├── apps-script/
│   └── Code.gs             # Private Google Sheets -> live JSON bridge for GitHub Pages
├── Start-Dashboard.command # One-click macOS launcher
├── Start-Dashboard.bat     # One-click Windows launcher
├── server.py               # Cross-platform Python 3 HTTP server & parallel Google Sheets poller
├── server.ps1              # Windows PowerShell/C# HTTP server & parallel Google Sheets poller
├── config.example.json     # Template configuration (copy to config.json)
├── public/
│   ├── index.html          # Dashboard markup & Data Source modal
│   ├── styles.css          # Dark Mode responsive & print-ready styling
│   └── app.js              # Real-time calculation engine, cloud/local sync, charts & CSV export
├── .gitignore              # Keeps config.json, tokens, and logs out of Git
├── .gitattributes          # Consistent CRLF/LF line endings
├── LICENSE                 # MIT License
└── README.md
```

## License

[MIT](LICENSE)
