import asyncio
import base64
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request

import websockets

ROOT = Path(__file__).resolve().parents[1]
OUT = Path('/opt/data/cache/scratch/chart_stability_proof')


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix='chart_proof_', dir='/opt/data/cache/scratch')
    process = subprocess.Popen([
        '/opt/data/bin/chromium', '--headless=new', '--no-sandbox', '--disable-gpu',
        '--disable-dev-shm-usage', '--no-first-run', '--remote-debugging-port=0',
        f'--user-data-dir={profile}', 'about:blank',
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port_file = Path(profile) / 'DevToolsActivePort'
        for _ in range(100):
            if port_file.exists():
                break
            await asyncio.sleep(.1)
        port = int(port_file.read_text().splitlines()[0])
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=5) as r:
            tabs = json.load(r)
        url = next(t['webSocketDebuggerUrl'] for t in tabs if t['type'] == 'page')
        async with websockets.connect(url, max_size=32 * 1024 * 1024) as ws:
            pending, events = {}, []
            counter = 0

            async def receive():
                async for raw in ws:
                    message = json.loads(raw)
                    if 'id' in message:
                        future = pending.pop(message['id'], None)
                        if future and not future.done():
                            future.set_result(message)
                    elif message.get('method') == 'Runtime.exceptionThrown':
                        events.append(message)

            reader = asyncio.create_task(receive())

            async def send(method, params=None):
                nonlocal counter
                counter += 1
                future = asyncio.get_running_loop().create_future()
                pending[counter] = future
                await ws.send(json.dumps({'id': counter, 'method': method, 'params': params or {}}))
                answer = await asyncio.wait_for(future, 30)
                assert 'error' not in answer, answer
                return answer.get('result', {})

            async def evaluate(expression):
                result = await send('Runtime.evaluate', {
                    'expression': expression, 'returnByValue': True, 'awaitPromise': True,
                })
                assert 'exceptionDetails' not in result, result
                return result.get('result', {}).get('value')

            async def wait(expression):
                for _ in range(150):
                    if await evaluate(expression):
                        return
                    await asyncio.sleep(.1)
                raise AssertionError(f'timeout: {expression}')

            for domain in ('Page', 'Runtime'):
                await send(domain + '.enable')
            await send('Page.addScriptToEvaluateOnNewDocument', {'source': '''
              window.proofErrors=[]; window.proofPosts=[];
              window.addEventListener('unhandledrejection', e=>proofErrors.push(String(e.reason)));
              const original=window.fetch;
              window.proofDelay='';
              window.fetch=async (url,opts={})=>{
                const method=String(opts.method||'GET').toUpperCase();
                if(!['GET','HEAD'].includes(method)){
                  proofPosts.push({url:String(url),method}); throw new Error('proof rejects mutation');
                }
                if (String(url).includes('/trades?')) window.proofTradesStarted=true;
                const response=await original(url,opts);
                if(window.proofDelay && String(url).includes(window.proofDelay))
                  await new Promise(resolve=>setTimeout(resolve,1500));
                return response;
              };
            '''})
            await send('Emulation.setDeviceMetricsOverride', {
                'width': 1440, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False,
            })
            await send('Page.navigate', {'url': 'http://127.0.0.1:8000/'})
            await wait('Boolean(window.SignalsPage)')
            await evaluate("switchTab('signals')")
            await wait('Boolean(SignalsState.detail && SignalsState.feed)')
            ids = await evaluate('''SignalsState.feed.history_signals.slice(0,2)
              .map(s=>({id:s.signal_id,symbol:s.symbol}))''')
            assert len(ids) == 2, 'requires two real history records'
            first, second = ids
            await evaluate("SignalsState.detailCache.clear();SignalsPage.setSidebarTab('history')")
            await wait(f"SignalsState.detail?.signal?.id === {first['id']}")
            await evaluate("SignalsState.detailCache.clear()")
            await evaluate(f"proofDelay='/signal/{first['id']}?';SignalsPage.selectSignal({first['id']},{json.dumps(first['symbol'])})")
            await asyncio.sleep(.1)
            await evaluate(f"SignalsPage.selectSignal({second['id']},{json.dumps(second['symbol'])})")
            await asyncio.sleep(2.5)
            assert await evaluate('SignalsState.detail.signal.id') == second['id']
            await evaluate("proofTradesStarted=false;proofDelay='/trades?';SignalsPage.setSidebarTab('backtest')")
            await wait("window.proofTradesStarted === true")
            await evaluate("SignalsPage.setSidebarTab('live')")
            await asyncio.sleep(3)
            assert await evaluate("SignalsState.selected && SignalsState.selected.kind !== 'bt_trade'")
            await evaluate("proofDelay='';switchTab('signals');SignalsPage.setSidebarTab('history')")
            await wait(f"SignalsState.detail?.signal?.id === {first['id']}")
            await evaluate("document.getElementById('sig-workspace').style.cssText='width:450px;flex:none'")
            await asyncio.sleep(.2)
            signal_size = await evaluate('''(()=>{const e=document.getElementById('sig-chart-container');
              return {container:e.clientWidth,chart:e.querySelector('table').getBoundingClientRect().width};})()''')
            assert abs(signal_size['container'] - signal_size['chart']) <= 2, signal_size
            await evaluate("document.getElementById('sig-workspace').style.cssText='';switchTab('cockpit')")
            await wait('Boolean(chart && candleSeries)')
            await evaluate('''window.proofData=[];
              const setData=candleSeries.setData.bind(candleSeries);
              candleSeries.setData=d=>{proofData.push({tf:currentTimeframe,step:d.length>1?d[1].time-d[0].time:null});return setData(d)};
              proofDelay='timeframe=H4';void selectTimeframe('H4');''')
            await asyncio.sleep(.1)
            await evaluate("selectTimeframe('M15')")
            await asyncio.sleep(2.5)
            frames = await evaluate('proofData')
            assert frames and all(f['tf'] == 'M15' and f['step'] == 900 for f in frames), frames
            await evaluate("proofDelay='';switchTab('btlab')")
            await evaluate("btLabShowRun(SignalsState.bt.runs.find(r=>!r.holdout_locked).id)")
            await wait("Boolean(document.querySelector('#btlab-equity table'))")
            # Display an existing unlocked run; never launch a new experiment.
            for width, height in ((1440,1000),(390,844)):
                await send('Emulation.setDeviceMetricsOverride', {
                    'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': width < 500,
                })
                await asyncio.sleep(.3)
                dimensions = await evaluate('''(()=>{const e=document.getElementById('btlab-equity');
                  return {container:e.clientWidth,chart:e.querySelector('table').getBoundingClientRect().width};})()''')
                assert abs(dimensions['container'] - dimensions['chart']) <= 2, dimensions
                await evaluate("switchTab('signals');SignalsPage.setSidebarTab('history')")
                await asyncio.sleep(.4)
                await evaluate("document.getElementById('sig-chart-container').scrollIntoView({block:'center'})")
                screenshot = await send('Page.captureScreenshot', {'format':'png'})
                (OUT / f'signals_{width}.png').write_bytes(base64.b64decode(screenshot['data']))
                await evaluate("switchTab('btlab')")
            assert not events, events
            assert not await evaluate('proofErrors'), await evaluate('proofErrors')
            assert not await evaluate('proofPosts'), await evaluate('proofPosts')
            print('PASS: stale detail, cross-tab selection, desktop/mobile chart widths; no JS errors or mutation attempts')
            reader.cancel()
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == '__main__':
    asyncio.run(main())
