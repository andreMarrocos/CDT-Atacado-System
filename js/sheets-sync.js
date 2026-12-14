/*
 * CDT Atacado System - shared online storage in a Google Sheet (Apps Script web app).
 * The web app URL is passed in the site link (#planilha=...) and kept on the device,
 * so it is never committed to this public repository.
 * See apps-script/Code.gs for the server side.
 */
(function (root) {
  'use strict';

  function isValidUrl(url) {
    return /^https:\/\/script\.google(usercontent)?\.com\/.+/.test(String(url || '').trim());
  }

  function create(url) {
    url = String(url || '').trim();
    if (!isValidUrl(url)) throw new Error('Link da planilha inválido (deve começar com https://script.google.com/)');

    async function parse(res) {
      const text = await res.text();
      let data;
      try { data = JSON.parse(text); } catch (e) { throw new Error('Resposta inválida da planilha (o script está publicado para "Qualquer pessoa"?)'); }
      if (!data || !data.ok) throw new Error((data && data.error) || 'erro na planilha');
      return data;
    }

    // Returns { orders: [...], deleted: [{ number, createdAt }] }
    async function listOrders() {
      const res = await fetch(url + (url.indexOf('?') === -1 ? '?' : '&') + 'action=list&t=' + Date.now(), { cache: 'no-store' });
      const data = await parse(res);
      return { orders: data.orders || [], deleted: data.deleted || [] };
    }

    // text/plain avoids a CORS preflight, which Apps Script does not answer.
    async function post(body) {
      const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify(body) });
      return parse(res);
    }

    // Returns { number, deleted? }: the sheet may give the order a new number if another phone used it first.
    async function saveOrder(order) {
      const data = await post({ action: 'save', order: order });
      return { number: data.number || order.number, deleted: !!data.deleted };
    }

    async function deleteOrder(number) {
      await post({ action: 'delete', number: number });
    }

    return { url, listOrders, saveOrder, deleteOrder };
  }

  root.SheetsSync = { create, isValidUrl };
})(self);
