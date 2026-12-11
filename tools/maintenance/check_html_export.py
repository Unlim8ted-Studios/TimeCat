"""Exercise an exported HTML in Chromium with real playback and downloads.

python -m tools.maintenance.check_html_export dist/TimeCat-playtest.html
Requires Playwright and its Chromium browser (or --browser PATH).
"""
import argparse
from functools import partial
import http.server
import io
import json
from pathlib import Path
import threading
import zipfile


def check(artifact,browser_path=None):
    from playwright.sync_api import sync_playwright
    artifact=Path(artifact).resolve()
    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self,*arguments):pass
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(artifact.parent)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as playwright:
            options={'headless':True,'args':['--autoplay-policy=no-user-gesture-required']}
            if browser_path:options['executable_path']=str(browser_path)
            browser=playwright.chromium.launch(**options)
            try:
                page=browser.new_page(viewport={'width':1280,'height':800},accept_downloads=True)
                errors=[];uploads=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.on('request',lambda request:uploads.append(request.url) if 'firestore.googleapis.com' in request.url or 'identitytoolkit.googleapis.com' in request.url else None)
                page.goto('http://127.0.0.1:'+str(server.server_port)+'/'+artifact.name,wait_until='domcontentloaded',timeout=120000)
                page.wait_for_function("document.body.dataset.ready==='true' || !document.getElementById('runtime-error').hidden",timeout=90000)
                assert page.locator('body').get_attribute('data-ready')=='true',page.locator('#runtime-error').text_content()
                config=page.evaluate('timecat.config')
                page.locator('#start').click();page.wait_for_timeout(3500)
                music=page.evaluate('Array.from(timecat.audio.voices).filter(v=>v.music).map(v=>v.name)')
                assert music,'Music did not decode/play'
                page.keyboard.down('d');page.wait_for_timeout(700);page.keyboard.up('d')
                if config['dev']:
                    page.locator('#menu-button').click();page.locator('#edit').click()
                    page.wait_for_function('timecat.editing',timeout=60000);page.wait_for_timeout(1200)
                    # Shared native editor at the fixed viewport: level-name inspector.
                    page.mouse.click(1105,338);page.keyboard.press('Control+A')
                    page.keyboard.type('Browser export check');page.keyboard.press('Tab');page.wait_for_timeout(500)
                    with page.expect_download(timeout=60000) as pending:page.locator('#export-edits').click()
                    archive=zipfile.ZipFile(pending.value.path())
                    manifest=json.loads(archive.read('changes.json'))
                    assert manifest['files'],'Inspector edit was not exported'
                    assert any(json.loads(archive.read(name)).get('level',{}).get('name')=='Browser export check' for name in manifest['files'])
                elif config['mode']=='playtest':
                    assert not page.locator('#edit').is_visible()
                    assert 'Demo' in page.locator('header').inner_text()
                    page.wait_for_timeout(8000)
                    with page.expect_download(timeout=30000) as pending:page.locator('#download-log').click()
                    report=json.loads(pending.value.path().read_text(encoding='utf-8'))
                    events={event['event'] for event in report['events']}
                    assert {'session_start','checkpoint','position','performance'}<=events,events
                    if not config['firebase']:assert not uploads,'Unconfigured export contacted Firebase'
                assert not page.locator('#runtime-error').text_content(),page.locator('#runtime-error').text_content()
                assert not errors,errors
                diagnostics=json.loads(page.evaluate('timecat.diagnostics()'))
                assert not [event for event in diagnostics['events'] if event['event'] in ('audio_decode_error','audio_unavailable','runtime_error')],diagnostics
                return {'mode':config['mode'],'music':music,'events':len(diagnostics['events']),'browser_errors':errors}
            finally:browser.close()
    finally:server.shutdown();server.server_close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifact',type=Path);parser.add_argument('--browser',type=Path)
    options=parser.parse_args();print(json.dumps(check(options.artifact,options.browser),indent=2))


if __name__=='__main__':main()
