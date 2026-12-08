"""CDP: derin bağlantı (uniq URL) gerçek tarayıcı doğrulaması. Geçici QA hesapları açar/siler; şifre basılmaz.

Kullanım: .venv/bin/python scripts/cdp_router_probe.py  (Chromium için --disable-dev-shm-usage şart: /dev/shm 64 MB)
"""
import asyncio, base64, json, secrets, shutil, subprocess, sys, tempfile, time, urllib.request
import websockets

sys.path.insert(0, '/opt/data/Sinyalci_Mumcu')
from src.security.users import get_store          # noqa: E402
from src.security.auth import generate_password   # noqa: E402

BASE = 'http://127.0.0.1:8000'
PORT = 9371
OUT = "/opt/data/cache/scratch/urlrouter"
results, errors_all = [], []


def check(name, ok, detail=None):
    results.append((name, bool(ok), detail))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'), flush=True)


async def session(ws_url, user, pw, scenario):
    async with websockets.connect(ws_url, max_size=80 * 1024 * 1024) as ws:
        n = [0]
        errs = []

        async def send(m, p=None):
            n[0] += 1
            i = n[0]
            await ws.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))

            async def wait():
                while True:
                    r = json.loads(await ws.recv())
                    if r.get('method') == 'Runtime.exceptionThrown':
                        d = r['params']['exceptionDetails']
                        errs.append((d.get('exception', {}).get('description') or d.get('text', ''))[:200])
                    if r.get('method') == 'Page.javascriptDialogOpening':
                        print('DIALOG', r['params'].get('type'), r['params'].get('message', '')[:120], 'during', m, flush=True)
                        await ws.send(json.dumps({'id': 900000 + i, 'method': 'Page.handleJavaScriptDialog', 'params': {'accept': True}}))
                    if r.get('id') == i:
                        return r.get('result', {})
            try:
                return await asyncio.wait_for(wait(), 30)
            except asyncio.TimeoutError:
                print('TIMEOUT', m, json.dumps(p)[:120], flush=True)
                return {}

        async def ev(e):
            r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True, 'awaitPromise': True})
            return r.get('result', {}).get('value')

        async def goto(url, wait=6):
            await send('Page.navigate', {'url': url})
            await asyncio.sleep(wait)

        async def fresh(url, wait=7):
            # Yeni sekmede link açma: önce başka belge, sonra tam yükleme (hashchange değil)
            await send('Page.navigate', {'url': 'about:blank'})
            await asyncio.sleep(0.5)
            await send('Page.navigate', {'url': url})
            await asyncio.sleep(wait)

        async def reload(wait=7):
            await send('Page.reload', {'ignoreCache': True})
            await asyncio.sleep(wait)

        async def shot(name):
            r = await send('Page.captureScreenshot', {'format': 'png'})
            p = f'{OUT}/{name}.png'
            open(p, 'wb').write(base64.b64decode(r['data']))
            return p

        await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
        await send('Network.clearBrowserCookies')
        await send('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        ctx = {'ev': ev, 'goto': goto, 'fresh': fresh, 'reload': reload, 'shot': shot, 'user': user, 'pw': pw}
        await scenario(ctx)
        errors_all.extend(errs)
        check(f'[{scenario.__name__}] konsolda JS istisnası yok', not errs, errs[:5])


async def login(c, start_url):
    await c['goto'](start_url, 4)
    path = await c['ev']('location.pathname + location.hash')
    await c['ev'](f"document.getElementById('login-username').value={json.dumps(c['user'])};"
                  f"document.getElementById('login-password').value={json.dumps(c['pw'])};"
                  "document.getElementById('login-submit').click();")
    await asyncio.sleep(9)
    return path


async def admin_flow(c):
    ev = c['ev']
    # 1) Oturumsuz derin link → /login (hash korunur) → giriş → aynı kayıt
    first = await login(c, BASE + '/#/sinyaller/gecmis/sinyal/1620')
    check('oturumsuz derin link girişe yönlenir, hash korunur', first == '/login#/sinyaller/gecmis/sinyal/1620', first)
    st = await ev("({h: location.hash, tab: activeTab, sel: SignalsState.selected, side: SignalsState.sidebarTab,"
                  " sub: document.getElementById('sig-detail-subtitle').innerText})")
    check('girişten sonra aynı geçmiş sinyal açılır', st['h'] == '#/sinyaller/gecmis/sinyal/1620' and st['tab'] == 'signals'
          and (st['sel'] or {}).get('signalId') == 1620 and st['side'] == 'history', st)
    await c['shot']('01_signal_after_login')
    # 2) F5 → aynı kayıt
    await c['reload']()
    st = await ev("({h: location.hash, tab: activeTab, sel: SignalsState.selected, title: document.getElementById('sig-detail-title').innerText,"
                  " copy: !!document.getElementById('sig-copy-link')})")
    check('F5 sonrası aynı sinyal + başlık dolu', st['h'] == '#/sinyaller/gecmis/sinyal/1620' and (st['sel'] or {}).get('signalId') == 1620
          and st['title'] not in ('', 'Sinyal Seçilmedi'), st)
    check('Linki kopyala düğmesi görünür', st['copy'], st)
    # 3) TF değişimi adrese yazılır, F5 korunur
    await ev("SignalsPage.setTimeframe('M15')"); await asyncio.sleep(2)
    await c['reload']()
    st = await ev("({h: location.hash, tf: SignalsState.tf})")
    check('Sinyaller TF adreste ve F5 sonrası M15', st == {'h': '#/sinyaller/gecmis/sinyal/1620?tf=M15', 'tf': 'M15'}, st)
    # 4) Kokpit sembol + TF
    await c['goto'](BASE + '/#/kokpit/XAUUSD/M15', 2)
    await c['reload']()
    st = await ev("({h: location.hash, tab: activeTab, sym: currentSymbol, tf: currentTimeframe,"
                  " title: document.getElementById('chart-title').innerText, bars: (document.querySelector('#chart-container canvas')||{}).width||0})")
    check('Kokpit F5: XAUUSD M15 açılır, grafik çizilir', st['tab'] == 'cockpit' and st['sym'] == 'XAUUSD' and st['tf'] == 'M15'
          and st['title'] == 'XAUUSD' and st['bars'] > 0 and st['h'] == '#/kokpit/XAUUSD/M15', st)
    await c['shot']('02_cockpit_xau_m15')
    await ev("selectSymbol('EURUSD')"); await asyncio.sleep(2)
    h1 = await ev('location.hash')
    hl0 = await ev('history.length')
    await ev("switchTab('operations')"); await asyncio.sleep(1)
    h2, hl1 = await ev('location.hash'), await ev('history.length')
    check('sembol seçimi adresi değiştirir (geçmiş şişmez), sekme geçmişe eklenir',
          h1 == '#/kokpit/EURUSD/M15' and h2 == '#/islemler' and hl1 == hl0 + 1, (h1, h2, hl0, hl1))
    await ev('history.back()'); await asyncio.sleep(2)
    st = await ev("({h: location.hash, tab: activeTab, sym: currentSymbol})")
    check('Geri tuşu Kokpit EURUSD’ye döner', st == {'h': '#/kokpit/EURUSD/M15', 'tab': 'cockpit', 'sym': 'EURUSD'}, st)
    await ev('history.forward()'); await asyncio.sleep(2)
    check('İleri tuşu İşlemler’e gider', await ev('activeTab') == 'operations')
    # 5) Watchlist dışı sembol linki → güvenli düşüş
    await c['fresh'](BASE + '/#/kokpit/BTCUSD/H4')
    st = await ev("({h: location.hash, sym: currentSymbol, tf: currentTimeframe})")
    check('yeni sekme: watchlist dışı sembol reddedilir, ilk sembol açılır', st['sym'] == 'XAUUSD' and st['h'] == '#/kokpit/XAUUSD/H4', st)
    before = await ev('location.hash')
    await ev("location.hash = '#/kokpit/BTCUSD/H1'"); await asyncio.sleep(2)
    st = await ev("({h: location.hash, sym: currentSymbol})")
    check('uygulama içi: watchlist dışı sembol ekranı değiştirmez, adres geri düzelir', st == {'h': before, 'sym': 'XAUUSD'}, (before, st))
    # 6) Sinyaller Backtest: ilk işlem seçilir, adres → F5 aynı işlem
    await c['fresh'](BASE + '/#/sinyaller/backtest', 10)
    st = await ev("({h: location.hash, sel: SignalsState.selected, run: SignalsState.bt.runId})")
    ok = (st['sel'] or {}).get('kind') == 'bt_trade' and st['h'] == f"#/sinyaller/backtest/kosu/{st['run']}/islem/{st['sel']['tradeId']}"
    check('Backtest sekmesi: seçili işlem adrese yazılır', ok, st)
    if ok:
        want = st['h']
        await c['reload'](10)
        st2 = await ev("({h: location.hash, sel: SignalsState.selected, sub: document.getElementById('sig-detail-subtitle').innerText})")
        check('Backtest işlemi F5 sonrası aynı', st2['h'] == want and st2['sel']['tradeId'] == st['sel']['tradeId'] and 'BT #' in st2['sub'], st2)
        await c['shot']('03_signals_bt_trade')
    # 7) Backtest Lab deney linki
    await c['fresh'](BASE + '/#/backtest/deney/E19', 12)
    st = await ev("({h: location.hash, tab: activeTab, t: document.getElementById('btlab-result-title').textContent})")
    check('Backtest Lab deney linki E19’u açar (en yeni koşu değil)', st['tab'] == 'btlab' and 'E19' in st['t'] and st['h'] == '#/backtest/deney/E19', st)
    await c['shot']('04_btlab_e19')
    # 8) Ayarlar alt sayfası + Strateji alt sekmesi
    await c['goto'](BASE + '/#/ayarlar/sistem', 2); await c['reload']()
    st = await ev("({h: location.hash, tab: activeTab, p: window.activeSettingsPage,"
                  " vis: !document.getElementById('settings-page-system').classList.contains('hidden')})")
    check('Ayarlar → Sistem linki', st == {'h': '#/ayarlar/sistem', 'tab': 'settings', 'p': 'system', 'vis': True}, st)
    await c['goto'](BASE + '/#/strateji/grafik', 2); await c['reload']()
    st = await ev("({h: location.hash, s: window.activeStrategySubtab, vis: !document.getElementById('strat-subtab-guide').classList.contains('hidden')})")
    check('Strateji → Grafik linki', st == {'h': '#/strateji/grafik', 's': 'guide', 'vis': True}, st)
    # 9) Notlar
    nid = await ev("fetch('/api/v1/notes?limit=1').then(r=>r.json()).then(d=>(d.items||[])[0]?.id||null)")
    if nid:
        await c['goto'](BASE + f'/#/notlar/{nid}', 2); await c['reload']()
        st = await ev("({h: location.hash, sel: NotesState.state.selectedId})")
        check('Not linki notu açar', st == {'h': f'#/notlar/{nid}', 'sel': nid}, st)
    # 10) Bozuk linkler
    for bad, want in (('#/sinyaller/canli/emir/abc', '#/sinyaller/canli'), ('#/yok/yok', '#/kokpit'), ('#/notlar/..%2Fetc', '#/notlar')):
        await c['fresh'](BASE + '/' + bad)
        h = await ev('location.hash')
        check(f'yeni sekme: bozuk link {bad} güvenli ekrana düşer', h.startswith(want), h)
    await c['goto'](BASE + '/#/islemler', 2)
    await ev("location.hash = '#/yok/yok'"); await asyncio.sleep(2)
    st = await ev("({h: location.hash, tab: activeTab})")
    check('uygulama içi: bilinmeyen adres açık ekranı korur, adres düzelir', st == {'h': '#/islemler', 'tab': 'operations'}, st)
    # 11) Linki kopyala adresi
    await c['goto'](BASE + '/#/sinyaller/gecmis/sinyal/1621', 2); await c['reload']()
    copied = await ev("(async()=>{let v=null;navigator.clipboard.writeText=async t=>{v=t};await AppRouter.copyLink(null);return v})()")
    check('Linki kopyala tam adresi verir', copied == BASE + '/#/sinyaller/gecmis/sinyal/1621', copied)


async def expert_flow(c):
    ev = c['ev']
    await login(c, BASE + '/#/backtest/kosu/1')
    st = await ev("({h: location.hash, tab: activeTab})")
    check('uzman: yetkisiz Backtest linki Kokpit’e düşer, adres düzelir', st['tab'] == 'cockpit' and st['h'].startswith('#/kokpit'), st)
    await c['goto'](BASE + '/#/ayarlar/admin', 2); await c['reload']()
    st = await ev("({h: location.hash, p: window.activeSettingsPage})")
    check('uzman: Ayarlar/Admin linki Hesabım (kullanıcı) sayfasına düşer', st == {'h': '#/ayarlar/kullanici', 'p': 'user'}, st)
    await c['shot']('05_expert_fallback')


def main():
    store = get_store()
    made = []
    try:
        for role, pages in (('admin', []), ('expert', ['cockpit'])):
            u, p = 'qa_url_' + secrets.token_hex(4), generate_password()
            made.append((store.create_user(u, p, role=role, pages=pages)['id'], u, p))
        tmp = tempfile.mkdtemp()
        pr = subprocess.Popen(['/opt/data/bin/chromium', '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--disable-dev-shm-usage',
                               f'--remote-debugging-port={PORT}', f'--user-data-dir={tmp}', 'about:blank'],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    t = next(x for x in json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json')) if x['type'] == 'page')
                    break
                except Exception:
                    time.sleep(0.3)
            asyncio.run(session(t['webSocketDebuggerUrl'], made[0][1], made[0][2], admin_flow))
            asyncio.run(session(t['webSocketDebuggerUrl'], made[1][1], made[1][2], expert_flow))
        finally:
            pr.terminate(); pr.wait(); shutil.rmtree(tmp, ignore_errors=True)
    finally:
        for uid, _, _ in made:
            store.delete_user(uid)
        left = [u['username'] for u in store.list_users() if u['username'].startswith('qa_url_')]
        print('QA hesapları silindi' if not left else f'SİLİNEMEDİ: {left}')
    fails = [r for r in results if not r[1]]
    print(f'\nSONUÇ: {len(results) - len(fails)}/{len(results)} PASS')
    sys.exit(1 if fails else 0)


main()
