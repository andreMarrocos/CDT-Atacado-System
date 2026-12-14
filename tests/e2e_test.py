"""End-to-end browser test: clicks the real UI, finishes orders and checks the PDF.

Covers: +/- steppers (full size on mobile), typed quantities, search, kits, display stands,
optional customer data + payment terms, PDF content, local persistence, editing, deleting,
claude.ai cloud mode (mocked) and shared Google Sheet storage (mocked Apps Script).

Usage: python3 tests/e2e_test.py  (needs: pip install playwright; Chrome/Chromium; pdftotext)
"""
import http.server, threading, functools, os, subprocess, re, json, base64
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get('CHROME', '/usr/bin/google-chrome')


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=ROOT)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def cents(text):
    return int(re.sub(r'[^0-9]', '', text))


def brl(c):
    return 'R$ ' + f'{c/100:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def plus(page, key, times=1):
    for _ in range(times):
        page.locator(f'.stepper[data-key="{key}"] button.plus').first.click()


def minus(page, key, times=1):
    for _ in range(times):
        page.locator(f'.stepper[data-key="{key}"] button.minus').first.click()


def check_steppers_fit(page):
    """Every visible stepper must be fully inside its card and 44px tall (easy to tap)."""
    bad = page.evaluate('''() => {
      const out = [];
      document.querySelectorAll('.card').forEach((card) => {
        const c = card.getBoundingClientRect();
        card.querySelectorAll('.stepper').forEach((s) => {
          const r = s.getBoundingClientRect();
          s.querySelectorAll('button').forEach((b) => {
            const br = b.getBoundingClientRect();
            if (br.height < 44 || br.width < 44) out.push('small ' + card.dataset.item);
          });
          if (r.right > c.right - 1 || r.left < c.left || r.right > window.innerWidth) out.push('clipped ' + card.dataset.item + ' ' + r.right + '>' + c.right);
        });
        const inp = card.querySelector('.stepper input');
        if (inp) {
          const bg = getComputedStyle(inp).backgroundColor;
          if (bg !== 'rgb(255, 255, 255)') out.push('input bg ' + bg);
        }
      });
      return out.slice(0, 5);
    }''')
    assert not bad, bad


def finish_and_get_pdf(page):
    page.click('#btn-finish')
    page.wait_for_selector('#done:not([hidden])')
    with page.expect_download() as dl:
        page.click('#btn-done-download')
    path = os.path.join('/tmp', dl.value.suggested_filename)
    dl.value.save_as(path)
    return path, subprocess.run(['pdftotext', '-layout', path, '-'], capture_output=True, text=True).stdout


def local_mode(browser, url, errors):
    ctx = browser.new_context(accept_downloads=True, viewport={'width': 360, 'height': 780})
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    assert page.locator('.card').count() == 147 + 39             # PDF catalog + new teas from the site
    check_steppers_fit(page)
    # Chás tab: all 52 teas (13 already in the catalog + 39 from the site)
    page.click('#tab-teas')
    assert page.locator('.card').count() == 52
    assert page.locator('.card', has_text='Hibisco').count() == 1 and page.locator('.card', has_text='Camomila').count() == 1
    check_steppers_fit(page)
    page.click('#tab-products')
    page.locator('.chip', has_text='Chás').click()
    assert page.locator('.card').count() == 52
    page.locator('.chip', has_text='Todos').click()

    plus(page, 'product:alecrim|30 g', 3)
    minus(page, 'product:alecrim|30 g', 1)                     # 2 x 33,75
    inp = page.locator('.stepper[data-key="product:chimichurri-defumado|100 g"] input')
    inp.fill('4'); inp.press('Enter')                          # 4 x 274,50
    page.fill('#search', 'parrilha'); page.wait_for_timeout(300)
    assert page.locator('.card').count() == 1
    plus(page, 'product:sal-de-parrilha|250 g')                # 1 x 111,00
    page.fill('#search', ''); page.wait_for_timeout(300)

    page.click('#tab-teas')
    plus(page, 'product:hibisco|50 g', 2)                       # 2 x 67,50 (site R$ 9,00 - 25% x 10)
    page.click('#tab-kits')
    assert page.locator('.card').count() == 12
    check_steppers_fit(page)
    plus(page, 'kit:kit-peixaria|100 g', 2)                    # 2 x 1.056,00

    page.click('#tab-displays')
    assert page.locator('.card').count() == 12
    check_steppers_fit(page)
    plus(page, 'display:expositor-gondola-1m|un', 2)
    plus(page, 'display:display-balcao-pequeno|un')
    page.locator('.chip', has_text='Gôndola').click()
    assert page.locator('.card').count() == 4

    expected = 2 * 3375 + 4 * 27450 + 11100 + 2 * 105600 + 2 * 6750
    assert cents(page.inner_text('#bar-total')) == expected, page.inner_text('#bar-total')
    assert page.inner_text('#bar-fardos') == str(2 + 4 + 1 + 16 + 2)

    page.click('#tab-selected')
    assert page.locator('.card').count() == 7
    check_steppers_fit(page)

    page.click('#btn-review')
    assert page.locator('.rline').count() == 7
    page.locator('.rline', has_text='Sal de Parrilha').locator('.remove').click()
    expected -= 11100
    page.locator('#review-lines .stepper[data-key="product:alecrim|30 g"] button.plus').click()
    expected += 3375
    assert cents(page.inner_text('#review-totals .grand')) == expected
    assert 'Expositores' in page.inner_text('#review-totals')

    # No field is mandatory: finish with an empty form first
    path, text = finish_and_get_pdf(page)
    assert brl(expected) in text, text
    assert 'A combinar' in text
    page.keyboard.press('Escape')

    # Then fill customer + payment data and save the same order again
    page.click('#btn-review')
    page.fill('[name=store]', 'Mercado São João')
    page.fill('[name=doc]', '12.345.678/0001-90')
    page.fill('[name=phone]', '(41) 99999-0000')
    page.fill('[name=address]', 'Rua XV de Novembro, 100 - Curitiba/PR')
    page.check('[name=addressConfirmed]')
    page.select_option('[name=paymentMethod]', 'Boleto')
    page.select_option('[name=paymentTerm]', '14/21/28 dias')
    page.fill('[name=notes]', 'Entregar pela manhã.')
    path, text = finish_and_get_pdf(page)
    for needle in ['Mercado São João', '12.345.678/0001-90', '(41) 99999-0000', 'Rua XV de Novembro',
                   '(confirmado)', 'Boleto · 14/21/28 dias', 'Entregar pela manhã.', 'Alecrim', 'Chimichurri Defumado',
                   'Kit Peixaria', 'Hibisco', 'Expositor de gôndola 1 m', 'Display de balcão pequeno', 'Expositores (sem valor):', brl(expected)]:
        assert needle in text, (needle, text)
    assert 'Sal de Parrilha' not in text
    # Clear quantity columns: "3 fardos" for products, "2 kits (16 fardos)" for kits, packages count
    assert 'Quantidade' in text and 'Pacotes' in text
    assert re.search(r'3 fardos\s+30', text), text
    assert re.search(r'4 fardos\s+40', text)
    assert '2 kits' in text and '(16 fardos)' in text
    # Factory picking list: no prices, kit flavors expanded and summed
    with page.expect_download() as dl:
        page.click('#btn-done-factory')
    fpath = os.path.join('/tmp', dl.value.suggested_filename); dl.value.save_as(fpath)
    ftext = subprocess.run(['pdftotext', '-layout', fpath, '-'], capture_output=True, text=True).stdout
    assert dl.value.suggested_filename.startswith('Fabrica-')
    assert 'Separação para a fábrica' in ftext and 'R$' not in ftext
    assert re.search(r'Tempero para Peixe[\s\S]{0,200}?100 g\s+Fardo\s+2\s+20', ftext), ftext
    assert re.search(r'Alecrim\s+30 g\s+Fardo\s+3\s+30', ftext)
    assert re.search(r'TOTAL\s+Fardos\s+25\s+250', ftext), ftext
    assert re.search(r'Hibisco\s+50 g\s+Fardo\s+2\s+20', ftext), ftext
    assert 'Expositor de gôndola 1 m' in ftext
    assert page.inner_text('#history-count') == '1'            # same order updated, not duplicated
    page.keyboard.press('Escape')

    # Persistence after reload
    page.reload()
    assert page.inner_text('#history-count') == '1'
    assert cents(page.inner_text('#bar-total')) == expected
    page.click('#btn-history')
    assert cents(page.locator('.hline .htop span').nth(1).inner_text()) == expected
    assert 'Boleto 14/21/28 dias' in page.inner_text('.hline .hmeta')

    page.keyboard.press('Escape')

    # Analysis view
    page.click('#btn-analysis')
    body = page.inner_text('#analysis-body')
    assert 'Mercado São João' in body and brl(expected) in body
    assert page.locator('.kpi').nth(0).locator('strong').inner_text() == '1'
    assert cents(page.locator('.kpi').nth(1).locator('strong').inner_text()) == expected
    assert page.locator('.chart .bar').count() == 1
    page.locator('.chart .bar').first.hover()
    assert not page.is_hidden('.chart-tip')
    page.fill('#an-query', 'nao existe'); page.wait_for_timeout(300)
    assert page.locator('.kpi').nth(0).locator('strong').inner_text() == '0'
    page.fill('#an-query', ''); page.wait_for_timeout(300)
    with page.expect_download() as dl:
        page.click('#an-csv')
    assert dl.value.suggested_filename.endswith('.csv')
    page.keyboard.press('Escape')
    page.click('#btn-history')

    # Delete: cancel keeps, confirm removes
    page.locator('.hline [data-h=del]').click(); page.click('#confirm-cancel')
    assert page.locator('.hline').count() == 1
    page.locator('.hline [data-h=del]').click(); page.click('#confirm-ok')
    assert page.locator('.hline').count() == 0
    page.keyboard.press('Escape')
    page.evaluate("document.getElementById('btn-new-order').click()")
    assert cents(page.inner_text('#bar-total')) == 0
    page.screenshot(path='/tmp/e2e-mobile.png')
    ctx.close()
    print('Local mode OK, total', brl(expected), path)


CLAUDE_MOCK = r'''
(() => {
  const store = JSON.parse(localStorage.getItem('__mockdb') || '{}');
  const persist = () => localStorage.setItem('__mockdb', JSON.stringify(store));
  window.__saved = [];
  const docRef = (path) => ({ id: path.split('/').pop(), path,
    get: async () => ({ id: path.split('/').pop(), exists: path in store, data: () => store[path] }),
    set: async (d) => { store[path] = JSON.parse(JSON.stringify(d)); persist(); },
    delete: async () => { delete store[path]; persist(); } });
  const db = { doc: docRef, collection: (cp) => ({ doc: (id) => docRef(cp + '/' + id),
    get: async () => { const docs = Object.keys(store).filter(k => k.startsWith(cp + '/') && k.split('/').length === cp.split('/').length + 1)
      .map(k => ({ id: k.split('/').pop(), exists: true, data: () => store[k] })); return { docs, size: docs.length, empty: !docs.length }; } }) };
  const user = { id: async () => 'u123' };
  const downloads = { save: async ({ filename, data }) => { window.__saved.push({ filename, size: data.size || data.length }); return { status: 'saved' }; } };
  window.claude = { use: async (n) => ({ db, user, downloads }[n] || null) };
})();
'''


def claude_mode(browser, url, errors):
    ctx = browser.new_context(viewport={'width': 400, 'height': 860})
    ctx.add_init_script(CLAUDE_MOCK)
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_function('window.CDTApp.Remote.ready === true')
    plus(page, 'product:curry|50 g', 2)
    page.click('#btn-review')
    page.fill('[name=store]', 'Empório Cloud')
    page.click('#btn-finish')
    page.click('#btn-done-download')
    page.wait_for_function('window.__saved.length === 1')
    assert page.evaluate('window.__saved')[0]['filename'].endswith('.pdf')
    page.wait_for_timeout(1500)
    mockdb = page.evaluate("localStorage.getItem('__mockdb')")
    assert page.is_hidden('#sheets-box')                       # sheet option hidden inside claude.ai
    ctx.close()

    ctx2 = browser.new_context(viewport={'width': 400, 'height': 860})
    ctx2.add_init_script(f"localStorage.setItem('__mockdb', {json.dumps(mockdb)});")
    ctx2.add_init_script(CLAUDE_MOCK)
    page = ctx2.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_function("document.getElementById('history-count').textContent === '1'")
    assert cents(page.inner_text('#bar-total')) == 2 * 5925
    ctx2.close()
    print('Claude cloud mode OK')


SHEET_URL = 'https://script.google.com/macros/s/TESTE123/exec'


class FakeSheet:
    """Python copy of apps-script/Code.gs behaviour (rows keyed by number, soft delete, renumbering)."""
    def __init__(self):
        self.rows = []   # dicts: number, createdAt, deleted, order

    def next_number(self, number):
        prefix = re.match(r'^(CDT-\d{8}-)', number).group(1)
        mx = max([int(r['number'][len(prefix):]) for r in self.rows if r['number'].startswith(prefix)] or [0])
        return prefix + str(mx + 1).zfill(3)

    def handle(self, route, request):
        if request.method == 'GET':
            body = {'ok': True, 'orders': [r['order'] for r in self.rows if not r['deleted']],
                    'deleted': [{'number': r['number'], 'createdAt': r['createdAt']} for r in self.rows if r['deleted']]}
            return route.fulfill(status=200, content_type='application/json', body=json.dumps(body))
        assert 'text/plain' in (request.headers.get('content-type') or '')   # no CORS preflight
        req = json.loads(request.post_data)
        if req['action'] == 'save':
            o = req['order']
            row = next((r for r in self.rows if r['number'] == o['number']), None)
            if row and row['createdAt'] != o['createdAt']:
                o['number'] = self.next_number(o['number']); row = None
            if row and row['deleted']:
                return route.fulfill(status=200, content_type='application/json', body=json.dumps({'ok': True, 'number': o['number'], 'deleted': True}))
            if row:
                row['order'] = o
            else:
                self.rows.append({'number': o['number'], 'createdAt': o['createdAt'], 'deleted': False, 'order': o})
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'ok': True, 'number': o['number']}))
        if req['action'] == 'delete':
            for r in self.rows:
                if r['number'] == req['number']:
                    r['deleted'] = True
            return route.fulfill(status=200, content_type='application/json', body='{"ok": true}')
        return route.fulfill(status=200, content_type='application/json', body='{"ok": false, "error": "x"}')


def sheets_mode(browser, url, errors):
    """Shared Google Sheet (mocked Apps Script): team link, orders from several phones, renumbering, delete."""
    sheet = FakeSheet()
    team_link = url + '#planilha=' + SHEET_URL.replace(':', '%3A').replace('/', '%2F')

    # Phone A opens the team link and makes an order.
    ctx = browser.new_context(viewport={'width': 400, 'height': 860})
    ctx.route('https://script.google.com/**', sheet.handle)
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(team_link)
    page.wait_for_function('window.CDTApp.Remote.kind === "sheets" && window.CDTApp.Remote.ready')
    assert '#planilha' not in page.url                          # link secret removed from the address bar
    plus(page, 'product:tomilho|30 g', 3)
    page.click('#btn-review')
    page.fill('[name=store]', 'Loja A')
    page.click('#btn-finish')
    page.wait_for_function('() => true')
    page.wait_for_timeout(800)
    assert len(sheet.rows) == 1 and sheet.rows[0]['order']['totalCents'] == 3 * 9225
    number_a = sheet.rows[0]['number']
    # edit & save again -> same row updated
    page.keyboard.press('Escape')
    plus(page, 'product:tomilho|30 g')
    page.click('#btn-review'); page.click('#btn-finish'); page.wait_for_timeout(800)
    assert len(sheet.rows) == 1 and sheet.rows[0]['order']['totalCents'] == 4 * 9225

    # Phone B already had a local order with the SAME number (made offline the same day).
    legacy = dict(sheet.rows[0]['order'])
    legacy.update({'createdAt': '2000-01-01T00:00:00.000Z', 'customer': {'store': 'Loja B'}})
    legacy.pop('updatedAt', None)
    ctx2 = browser.new_context(viewport={'width': 400, 'height': 860})
    ctx2.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('cdt-atacado.orders.v1', JSON.stringify([%s])); }" % json.dumps(legacy))
    ctx2.route('https://script.google.com/**', sheet.handle)
    page2 = ctx2.new_page()
    page2.on('pageerror', lambda e: errors.append(str(e)))
    page2.goto(team_link)
    page2.wait_for_function('window.CDTApp.Remote.ready && window.CDTApp.state.orders.length === 2')
    page2.wait_for_timeout(800)
    nums = sorted(r['number'] for r in sheet.rows)
    assert len(sheet.rows) == 2 and len(set(nums)) == 2, nums   # B's order got a new number
    b_row = next(r for r in sheet.rows if r['order']['customer'].get('store') == 'Loja B')
    assert b_row['number'] != number_a
    local_nums = sorted(page2.evaluate('window.CDTApp.state.orders.map(o => o.number)'))
    assert local_nums == nums, (local_nums, nums)

    # Phone A sees B's order when opening the list.
    page.keyboard.press('Escape')
    page.click('#btn-history')
    page.wait_for_function('document.querySelectorAll("#history .hline").length === 2')
    assert 'Loja B' in page.inner_text('#history-list')
    assert 'planilha do Google Drive' in page.inner_text('#storage-label')
    # A deletes B's order: B must not bring it back.
    page.locator('.hline[data-number="%s"] [data-h=del]' % b_row['number']).click()
    page.click('#confirm-ok'); page.wait_for_timeout(800)
    assert b_row['deleted']
    page2.click('#btn-history')
    page2.wait_for_function('window.CDTApp.state.orders.length === 1')
    page2.wait_for_timeout(500)
    assert not b_row['order'].get('_resurrected') and sum(1 for r in sheet.rows if not r['deleted']) == 1
    ctx.close(); ctx2.close()

    # Sheet offline: order stays on the phone, no crash.
    ctx3 = browser.new_context(viewport={'width': 400, 'height': 860})
    ctx3.route('https://script.google.com/**', lambda route, request: route.abort())
    page3 = ctx3.new_page()
    page3.on('pageerror', lambda e: errors.append(str(e)))
    page3.goto(team_link)
    page3.wait_for_timeout(800)
    plus(page3, 'product:tomilho|30 g')
    page3.click('#btn-review'); page3.click('#btn-finish'); page3.wait_for_timeout(500)
    assert page3.evaluate('window.CDTApp.state.orders.length') == 1
    page3.keyboard.press('Escape'); page3.click('#btn-history')
    assert 'Sem conexão com a planilha' in page3.inner_text('#storage-label')
    ctx3.close()
    print('Google Sheet mode OK')


def fitinha_mode(browser, url, errors):
    """Per-line packaging: fardo (default) or fitinha, same price, 10 packages each."""
    ctx = browser.new_context(accept_downloads=True, viewport={'width': 360, 'height': 780})
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    plus(page, 'product:alecrim|30 g', 3)
    plus(page, 'product:oregano|30 g', 2)
    page.click('#tab-kits'); plus(page, 'kit:kit-peixaria|30 g')
    total = cents(page.inner_text('#bar-total'))
    page.click('#btn-review')
    page.locator('.rline', has_text='Alecrim').locator('[data-pack=fitinha]').click()
    page.locator('.rline', has_text='Kit Peixaria').locator('[data-pack=fitinha]').click()
    assert cents(page.inner_text('#review-totals .grand')) == total          # same price
    tot = page.inner_text('#review-totals')
    assert 'Total de fardos\n2' in tot.replace('\t', '\n') or re.search(r'Total de fardos\s+2', tot), tot
    assert re.search(r'Total de fitinhas\s+11', tot), tot
    assert '3 fitinhas' in page.inner_text('.rline:has-text("Alecrim")')
    # packaging survives reload (draft)
    page.keyboard.press('Escape'); page.reload(); page.click('#btn-review')
    assert page.locator('.rline', has_text='Alecrim').locator('[data-pack=fitinha].on').count() == 1
    # bulk switch, then back
    page.click('[data-pack-all=fitinha]')
    assert page.locator('.pack-toggle .seg.on[data-pack=fitinha]').count() == 3
    page.click('[data-pack-all=fardo]')
    assert page.locator('.pack-toggle .seg.on[data-pack=fitinha]').count() == 0
    page.locator('.rline', has_text='Alecrim').locator('[data-pack=fitinha]').click()
    page.locator('.rline', has_text='Kit Peixaria').locator('[data-pack=fitinha]').click()
    path, text = finish_and_get_pdf(page)
    assert re.search(r'3 fitinhas\s+30', text), text
    assert re.search(r'2 fardos\s+20', text), text
    assert re.search(r'1 kit em\s[\s\S]{0,120}?fitinha', text) and '(8 fitinhas)' in text and '8 sabores:' in text
    assert re.search(r'Total de fitinhas:\s+11', text) and re.search(r'Total de fardos:\s+2', text)
    assert brl(total) in text
    with page.expect_download() as dl:
        page.click('#btn-done-factory')
    fpath = os.path.join('/tmp', dl.value.suggested_filename); dl.value.save_as(fpath)
    ftext = subprocess.run(['pdftotext', '-layout', fpath, '-'], capture_output=True, text=True).stdout
    assert re.search(r'Alecrim\s+30 g\s+FITINHA\s+3\s+30', ftext), ftext
    assert re.search(r'Orégano\s+30 g\s+Fardo\s+2\s+20', ftext), ftext
    assert re.search(r'Tempero para Peixe[\s\S]{0,200}?30 g\s+FITINHA\s+1\s+10', ftext), ftext
    # editing the saved order keeps packaging
    page.keyboard.press('Escape'); page.evaluate("document.getElementById('btn-new-order').click()")
    page.click('#btn-history'); page.locator('.hline [data-h=edit]').click()
    page.click('#btn-review')
    assert page.locator('.pack-toggle .seg.on[data-pack=fitinha]').count() == 2
    ctx.close()
    print('Fitinha OK')


def freight_mode(browser, url, errors):
    """Optional freight typed before finishing: empty = frete grátis, value adds to the total."""
    ctx = browser.new_context(accept_downloads=True, viewport={'width': 360, 'height': 780})
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    plus(page, 'product:alecrim|30 g', 2)                        # 67,50
    products = 2 * 3375
    page.click('#btn-review')
    assert 'Grátis' in page.inner_text('#review-totals')
    assert cents(page.inner_text('#review-totals .grand')) == products
    # typed with comma, updates while typing
    page.fill('#freight', '45,90')
    assert cents(page.inner_text('#review-totals .grand')) == products + 4590
    assert cents(page.inner_text('#bar-total')) == products + 4590
    page.locator('#freight').press('Enter')
    assert page.input_value('#freight') == '45,90'
    # survives reload (draft)
    page.keyboard.press('Escape'); page.reload(); page.click('#btn-review')
    assert page.input_value('#freight') == '45,90'
    # changing items keeps freight and re-sums
    page.locator('#review-lines .stepper[data-key="product:alecrim|30 g"] button.plus').click()
    products += 3375
    assert cents(page.inner_text('#review-totals .grand')) == products + 4590
    path, text = finish_and_get_pdf(page)
    assert re.search(r'Subtotal dos produtos:\s+' + re.escape(brl(products)), text), text
    assert re.search(r'Frete:\s+R\$ 45,90', text), text
    assert re.search(r'TOTAL:\s+' + re.escape(brl(products + 4590)), text), text
    assert 'com frete de R$ 45,90' in page.inner_text('#done-body')
    page.keyboard.press('Escape')
    # history and analysis show the value with freight
    page.click('#btn-history')
    assert cents(page.locator('.hline .htop span').nth(1).inner_text()) == products + 4590
    page.keyboard.press('Escape')
    page.click('#btn-analysis')
    assert cents(page.locator('.kpi').nth(1).locator('strong').inner_text()) == products + 4590
    assert 'Frete cobrado' in page.inner_text('.kpis') and '45,90' in page.inner_text('.kpis')
    page.keyboard.press('Escape')
    # clear freight -> frete grátis, same order updated
    page.click('#btn-review')
    page.click('#freight-clear')
    assert page.input_value('#freight') == ''
    assert 'Grátis' in page.inner_text('#review-totals')
    path, text = finish_and_get_pdf(page)
    assert re.search(r'Frete:\s+Grátis', text) and re.search(r'TOTAL:\s+' + re.escape(brl(products)), text), text
    assert 'frete grátis' in page.inner_text('#done-body')
    assert page.inner_text('#history-count') == '1'
    # new order starts with no freight
    page.keyboard.press('Escape'); page.evaluate("document.getElementById('btn-new-order').click()")
    plus(page, 'product:alecrim|30 g'); page.click('#btn-review')
    assert page.input_value('#freight') == '' and 'Grátis' in page.inner_text('#review-totals')
    ctx.close()
    print('Freight OK')


def main():
    srv = serve()
    url = f'http://127.0.0.1:{srv.server_port}/index.html'
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=['--no-sandbox'])
        local_mode(browser, url, errors)
        claude_mode(browser, url, errors)
        sheets_mode(browser, url, errors)
        fitinha_mode(browser, url, errors)
        freight_mode(browser, url, errors)
        browser.close()
    srv.shutdown()
    assert not errors, errors
    print('E2E OK')


if __name__ == '__main__':
    main()
