/**
 * SNS Agro — Private Google Sheets Live JSON Bridge (Google Apps Script)
 *
 * Keeps all 3 Google Sheets 100% private while serving real-time JSON to the
 * GitHub Pages dashboard (https://ultiga.github.io/SNS-Agro-beta/).
 *
 * Setup (takes ~2 minutes):
 * 1. Open https://script.google.com and click "New project".
 * 2. Paste this file into Code.gs and fill in your 3 Spreadsheet IDs below.
 * 3. (Optional) Set ACCESS_KEY to a secret passphrase of your choice.
 * 4. Click "Deploy" -> "New deployment" -> Type: "Web app".
 *    - Execute as: "Me"
 *    - Who has access: "Anyone"
 * 5. Copy the Web App URL (https://script.google.com/macros/s/.../exec),
 *    open the live dashboard, click "Data Source" -> "Apps Script (Private)",
 *    and paste your Web App URL (and Access Key if set).
 */

const CONFIG = {
  // Optional: set a secret key (passed as ?key=YOUR_KEY from the dashboard)
  ACCESS_KEY: "",

  spreadsheets: {
    completedEntries: {
      id: "YOUR_COMPLETED_JOM_ENTRY_SPREADSHEET_ID",
      sheetName: "Sheet1",
      range: "A1:H"
    },
    jobTypes: {
      id: "YOUR_JOB_TYPE_SPREADSHEET_ID",
      sheetName: "Sheet1",
      range: "A1:D"
    },
    upah: {
      id: "YOUR_UPAH_SPREADSHEET_ID",
      sheetName: "Sheet1",
      range: "A1:D"
    }
  }
};

function normalizeCell_(val) {
  if (val instanceof Date) {
    return Utilities.formatDate(val, Session.getScriptTimeZone(), "yyyy-MM-dd");
  }
  return val === null || val === undefined ? "" : val;
}

function readSheetValues_(spec) {
  const ss = SpreadsheetApp.openById(spec.id);
  const sheet = spec.sheetName ? ss.getSheetByName(spec.sheetName) : ss.getSheets()[0];
  if (!sheet) return [];

  const lastRow = sheet.getLastRow();
  if (lastRow < 1) return [];

  const rangeNotation = spec.range.indexOf(":") >= 0
    ? spec.range.replace(/([A-Z]+)$/, "$1" + lastRow)
    : spec.range;
  const raw = sheet.getRange(rangeNotation).getValues();
  return raw.map(function (row) {
    return row.map(normalizeCell_);
  });
}

function doGet(e) {
  const providedKey = (e && e.parameter && e.parameter.key) ? String(e.parameter.key) : "";
  if (CONFIG.ACCESS_KEY && providedKey !== CONFIG.ACCESS_KEY) {
    return ContentService
      .createTextOutput(JSON.stringify({ error: "Unauthorized: invalid access key." }))
      .setMimeType(ContentService.MimeType.JSON);
  }

  try {
    const payload = {
      syncedAt: new Date().toISOString(),
      meta: {
        completedEntriesId: CONFIG.spreadsheets.completedEntries.id,
        jobTypesId: CONFIG.spreadsheets.jobTypes.id,
        upahId: CONFIG.spreadsheets.upah.id
      },
      sheets: {
        completedEntries: readSheetValues_(CONFIG.spreadsheets.completedEntries),
        jobTypes: readSheetValues_(CONFIG.spreadsheets.jobTypes),
        upah: readSheetValues_(CONFIG.spreadsheets.upah)
      }
    };

    return ContentService
      .createTextOutput(JSON.stringify(payload))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ error: err && err.message ? err.message : String(err) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}
