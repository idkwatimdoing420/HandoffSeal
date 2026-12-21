"""Optional Playwright integration test on a disposable runner."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright
from install import install, sample
import projects


def smoke():
    with tempfile.TemporaryDirectory(prefix='Test with spaces ') as tmp, sync_playwright() as pw:
        home = Path(tmp)
        os.environ['HANDOFFSEAL_HOME'] = tmp
        app = install(home, desktop=home)
        repo = sample(home)
        projects.register(repo,home)
        browser = pw.chromium.launch(executable_path=os.environ['HANDOFFSEAL_TEST_CHROMIUM']) if os.environ.get('HANDOFFSEAL_TEST_CHROMIUM') else pw.chromium.launch(channel='msedge' if os.name=='nt' else 'chrome')
        page = browser.new_page(permissions=['clipboard-write','clipboard-read'])
        errors = []
        page.on('pageerror',lambda e: errors.append(str(e)))

        def start():
            p = subprocess.Popen([sys.executable,str(app/'handoffseal.py'),'dashboard','--no-browser'],
                                 cwd=repo,stdout=subprocess.PIPE,text=True)
            page.goto(p.stdout.readline().strip())
            page.wait_for_selector('text=Needs attention')
            return p

        def click(label):
            page.get_by_role('button',name=label,exact=True).click(timeout=5000)

        p = start()
        try:
            click('Conflicts')
            assert 'Synthetic log B' in page.inner_text('#panel')
            click('Requirements')
            page.get_by_role('button',name='Review',exact=True).last.click()
            page.fill('#agent','owner')
            page.select_option('#value','fail')
            page.fill('#note','<img src=x> independent review')
            click('Save update')
            page.wait_for_selector('dialog',state='hidden')
            click('Scorecards')
            assert '50%' in page.inner_text('#panel') and '100%' in page.inner_text('#panel')
            click('Trends')
            assert '50%' in page.inner_text('#panel')
            click('Recovery')
            page.locator('details summary').first.click()
            assert 'Run the Linux suite' in page.inner_text('#panel')
            click('Connections')
            page.wait_for_selector('text=No client read recorded')
            assert 'Public publication: disabled' in page.inner_text('#panel')
            assert 'AI-provider sharing: Denied' in page.inner_text('#panel')
            page.select_option('[aria-label="AI sharing permission"]','read')
            page.once('dialog',lambda d:d.dismiss())
            click('Set sharing permission')
            assert 'AI-provider sharing: Denied' in page.inner_text('#panel')
            page.select_option('[aria-label="AI sharing permission"]','read')
            page.once('dialog',lambda d:d.accept())
            click('Set sharing permission')
            page.wait_for_selector('text=AI-provider sharing: Read-only')
            page.select_option('[aria-label="AI sharing permission"]','deny')
            page.once('dialog',lambda d:d.accept())
            click('Set sharing permission')
            page.wait_for_selector('text=AI-provider sharing: Denied')
            assert not page.locator('#panel pre').count() or 'mcp add' not in page.inner_text('#panel')
            page.once('dialog',lambda d:d.dismiss())
            click('Connect Claude Code')
            assert 'Connect Claude Code' in page.inner_text('#panel')
            page.once('dialog',lambda d:d.accept())
            click('Connect Claude Code')
            page.wait_for_selector('text=Copy configuration')
            click('Test local bridge')
            page.wait_for_selector('text=Local bridge passed.')
            click('Check again')
            page.wait_for_selector('text=No client read recorded')
            for client in ['codex','gemini','chatgpt','claude']:
                page.select_option('[aria-label="AI client"]',client)
                if client!='claude':
                    labels={'codex':'Codex CLI','gemini':'Gemini CLI','chatgpt':'ChatGPT · Secure MCP Tunnel'}
                    page.once('dialog',lambda d:d.accept())
                    click('Connect '+labels[client])
                assert client in page.locator('#panel pre').last.inner_text()
            click('Tasks')
            click('Update')
            page.fill('#agent','owner')
            page.select_option('#value','done')
            page.fill('#note','finished')
            click('Save update')
            page.wait_for_selector('dialog',state='hidden')
            click('Copy handoff')
            page.wait_for_selector('text=Copied')
            assert 'finished' in page.evaluate('navigator.clipboard.readText()')
            with page.expect_download() as dl:
                click('Export bundle')
            file = home/'out.json'
            dl.value.save_as(file)
            p.kill()
            p.wait()
            p = start()
            click('History')
            assert 'finished' in page.inner_text('#panel') and page.locator('img').count()==0
            page.once('dialog',lambda d:d.accept())
            with page.expect_response('**/api') as response:
                page.set_input_files('#file',file)
            assert response.value.ok and page.is_hidden('#error')
            click('Benchmarks')
            click('Run suite')
            page.wait_for_selector('text=Explicit reopen')
            assert page.locator('.good').count()==20
            page.set_viewport_size({'width':375,'height':820})
            for tab in ('History','Requirements','Scorecards','Trends','Recovery','Connections','Benchmarks'):
                click(tab)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),tab
            page.locator('#metrics button').last.click()
            assert 'Scorecards' in page.inner_text('#panel')
            page.context.set_offline(True)
            click('Refresh')
            page.wait_for_selector('#error:visible',timeout=5000)
            assert 'Cannot reach HandoffSeal' in page.inner_text('#error')
            assert page.is_disabled('#add')
            click('Benchmarks')
            click('Run suite')
            page.wait_for_selector('text=Run suite')
            page.context.set_offline(False)
            page.wait_for_selector('#add:enabled',timeout=35000)  # no manual refresh
            click('Tasks')
            click('Record update')
            page.select_option('#kind','task')
            page.fill('#key','lost-response')
            page.fill('#agent','owner')
            page.fill('#note','saved once even if reply is lost')
            def lose_save(route):
                if route.request.post_data_json.get('op')=='record':
                    response=route.fetch()
                    assert response.ok
                    route.abort()
                else:
                    route.continue_()
            page.route('**/api',lose_save)
            click('Save update')
            page.wait_for_selector('text=Save not confirmed.')
            page.unroute('**/api',lose_save)
            page.wait_for_selector('#add:enabled',timeout=35000)
            assert page.locator('#form button.primary').is_disabled()
            assert page.input_value('#note')=='saved once even if reply is lost'
            click('Cancel')
            click('History')
            assert page.locator('#panel .row').filter(has_text='saved once even if reply is lost').count()==1
            click('Benchmarks')
            click('Run suite')
            page.wait_for_selector('text=20 / 20 passed')
            click('Record update')
            click('Cancel')
            assert not errors,errors
            print('Browser workflow passed')
        finally:
            p.kill()
            p.wait()
            browser.close()


if __name__ == '__main__':
    smoke()
