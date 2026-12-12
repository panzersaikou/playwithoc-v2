"""Optional UI check. Requires Playwright and a browser; start the server first."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path=shutil.which('chromium'))
    page=browser.new_page(viewport={'width':1480,'height':1080},device_scale_factor=1)
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto('http://127.0.0.1:8020')
    expect(page.locator('#storyTitle')).not_to_have_text('选择一个实验案例')
    # Exercise a pre-v2.2 snapshot with two unconfirmed locations.
    snapshot = page.evaluate('workspace.story')
    for e in snapshot['events']:
        e.pop('attributes', None)
    for e in snapshot['events'][:2]:
        e['location_status'] = 'proposed'
    page.locator('#importFile').set_input_files({'name': 'old.json', 'mimeType': 'application/json',
                                                'buffer': json.dumps(snapshot).encode()})
    expect(page.locator('#batchRows input')).to_have_count(2)
    page.locator('#batchToggle').click()
    page.locator('#batchAll').check()
    page.locator('#batchPlace').select_option(label='工坊')
    page.locator('#batchSave').click()
    expect(page.locator('#toolStatus')).to_contain_text('只保存到图')
    expect(page.locator('#batchRows input')).to_have_count(0)
    page.locator('#findText').fill('钟楼入口')
    page.locator('#findButton').click()
    expect(page.locator('.match-card')).to_have_count(3)
    page.locator('#similarButton').click()
    expect(page.locator('#matchHeading')).to_contain_text('相似')
    page.locator('.match-card').first.click()
    expect(page.locator('#pointList')).to_be_visible()
    page.locator('#clearMatches').click()
    page.get_by_role('button',name='载入案例',exact=True).click()
    expect(page.locator('#eventCancelled')).to_be_checked()
    page.get_by_role('button',name='分析改动范围',exact=True).click()
    expect(page.locator('#resultSummary')).to_contain_text('2 个事件必须修复')
    expect(page.locator('#impactRows tr')).to_have_count(4)
    page.get_by_role('button',name='提交修订',exact=True).click()
    expect(page.locator('#notice')).to_contain_text('Cannot commit unresolved contracts')
    page.locator('#repairEditor').evaluate('(e) => e.scrollIntoView()')
    page.locator('#manualRepair summary').click()
    page.locator('#repairEditor').fill('{"e2":{"status":"cancelled"},"e4":{"status":"cancelled"}}')
    page.get_by_role('button',name='提交修订',exact=True).click()
    expect(page.locator('#versionLabel')).to_contain_text('v2')
    page.get_by_role('button',name='建立分支',exact=True).click()
    expect(page.locator('#storyTitle')).to_contain_text('分支')
    page.locator('#scenarioSelect').select_option('alternative_source')
    page.get_by_role('button',name='载入案例',exact=True).click()
    page.get_by_role('button',name='分析改动范围',exact=True).click()
    expect(page.locator('#resultSummary')).to_contain_text('1 个事件必须修复')
    page.locator('#graphAfter').check()
    page.locator('#scenarioSelect').select_option('event_references')
    page.get_by_role('button',name='载入案例',exact=True).click()
    page.get_by_role('button',name='分析改动范围',exact=True).click()
    expect(page.locator('#resultSummary')).to_contain_text('2 个事件必须修复')
    page.get_by_role('button',name='模型重写并验证',exact=True).click()
    expect(page.locator('#notice')).to_contain_text('Set LLM_API_KEY')
    page.locator('#scenarioSelect').select_option('cross_character')
    page.get_by_role('button',name='载入案例',exact=True).click()
    page.get_by_role('button',name='分析改动范围',exact=True).click()
    expect(page.locator('#resultSummary')).to_contain_text('2 个事件必须修复')
    page.locator('#graphAfter').uncheck()
    page.evaluate('window.scrollTo(0,0)')
    (ROOT/'artifacts').mkdir(exist_ok=True)
    page.screenshot(path=str(ROOT/'artifacts/workspace-preview.png'),full_page=True)
    mobile=browser.new_page(viewport={'width':390,'height':844})
    mobile.goto('http://127.0.0.1:8020')
    expect(mobile.locator('#eventList .event-card').first).to_be_visible()
    assert mobile.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile overflow'
    assert not errors, errors
    print('UI checks passed: bulk locations, search, similar beats, preview, blocked commit, repair commit, branch, alternative source, references, missing-key error, mobile layout.')
    browser.close()
