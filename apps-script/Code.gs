/**
 * CDT Atacado System - shared order storage in a Google Sheet.
 *
 * Paste this file into Extensions > Apps Script of the spreadsheet, then
 * Deploy > New deployment > Web app (Execute as: Me, Who has access: Anyone).
 * The web app URL is the "planilha" link used by the site.
 *
 * Every order is one row of the "Pedidos" sheet: readable summary columns plus the
 * full order JSON (last column), which is what the site reads back.
 * Deleting an order only marks the row as deleted, so nothing is lost by accident.
 */
// Fill in the spreadsheet id when the script is NOT created from the sheet's Extensions menu
// (the id is the part between /d/ and /edit in the sheet's address).
const SPREADSHEET_ID = '';
const SHEET_NAME = 'Pedidos';
const HEADERS = ['Número', 'Criado em', 'Editado em', 'Cliente / loja', 'CNPJ', 'Telefone',
  'Pagamento', 'Prazo', 'Fardos', 'Frete (R$)', 'Total (R$)', 'Excluído em', 'JSON'];
const COL = { number: 1, created: 2, updated: 3, deleted: 12, json: 13 };

function sheet_() {
  const ss = SPREADSHEET_ID ? SpreadsheetApp.openById(SPREADSHEET_ID) : SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET_NAME);
  if (!sh) {
    sh = ss.insertSheet(SHEET_NAME);
    sh.appendRow(HEADERS);
    sh.setFrozenRows(1);
    // Keep ids, dates, CNPJ and phone as typed (no automatic date/number conversion).
    ['A:H', 'L:M'].forEach((a) => sh.getRange(a).setNumberFormat('@'));
    sh.getRange(1, 1, 1, HEADERS.length).setFontWeight('bold');
  }
  return sh;
}

function rows_(sh) {
  const n = sh.getLastRow() - 1;
  return n > 0 ? sh.getRange(2, 1, n, HEADERS.length).getValues() : [];
}

// createdAt as the site sent it (read from the order JSON; the date column may be reformatted).
function created_(r) {
  try { return String(JSON.parse(r[COL.json - 1]).createdAt || ''); } catch (e) { return String(r[COL.created - 1]); }
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

// Next free number for the same day, e.g. CDT-20261214-004.
function nextNumber_(rows, number) {
  const m = String(number).match(/^(CDT-\d{8}-)/);
  const prefix = m ? m[1] : 'CDT-' + Utilities.formatDate(new Date(), 'America/Sao_Paulo', 'yyyyMMdd') + '-';
  let max = 0;
  rows.forEach((r) => {
    const n = String(r[0]);
    if (n.indexOf(prefix) === 0) max = Math.max(max, parseInt(n.slice(prefix.length), 10) || 0);
  });
  return prefix + String(max + 1).padStart(3, '0');
}

function rowFor_(o) {
  const c = o.customer || {};
  return [o.number, o.createdAt || '', o.updatedAt || '', c.store || c.name || '', c.cnpj || '', c.phone || '',
    c.paymentMethod || '', c.paymentTerm || '', o.totalFardos || 0, (o.freightCents || 0) / 100,
    (o.totalCents || 0) / 100, '', JSON.stringify(o)];
}

function doGet() {
  const rows = rows_(sheet_());
  const orders = [];
  const deleted = [];
  rows.forEach((r) => {
    if (r[COL.deleted - 1]) { deleted.push({ number: String(r[0]), createdAt: created_(r) }); return; }
    try { orders.push(JSON.parse(r[COL.json - 1])); } catch (e) { /* skip a broken row */ }
  });
  return json_({ ok: true, orders: orders, deleted: deleted });
}

function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const req = JSON.parse(e.postData.contents);
    const sh = sheet_();
    const rows = rows_(sh);
    const find = (num) => rows.findIndex((r) => String(r[0]) === String(num));

    if (req.action === 'save') {
      const o = req.order;
      if (!o || !o.number) return json_({ ok: false, error: 'pedido sem número' });
      let i = find(o.number);
      // Same number but a different order (made on another phone the same day): give it a new number.
      if (i >= 0 && created_(rows[i]) !== String(o.createdAt || '')) {
        o.number = nextNumber_(rows, o.number);
        i = -1;
      }
      // An order deleted on another phone is not brought back.
      if (i >= 0 && rows[i][COL.deleted - 1]) return json_({ ok: true, number: o.number, deleted: true });
      const values = rowFor_(o);
      if (i >= 0) sh.getRange(i + 2, 1, 1, values.length).setValues([values]);
      else sh.appendRow(values);
      return json_({ ok: true, number: o.number });
    }

    if (req.action === 'delete') {
      const i = find(req.number);
      if (i >= 0) sh.getRange(i + 2, COL.deleted).setValue(new Date().toISOString());
      return json_({ ok: true });
    }

    return json_({ ok: false, error: 'ação desconhecida' });
  } catch (err) {
    return json_({ ok: false, error: String(err) });
  } finally {
    lock.releaseLock();
  }
}
