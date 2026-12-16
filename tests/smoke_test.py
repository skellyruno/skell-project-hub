from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
HTML=(ROOT/'skelly_project_hub.html').read_text(encoding='utf-8')
INIT='''(()=>{
const values=new Map();window.__memoryStore=values;
Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem(k){return values.has(k)?values.get(k):null},setItem(k,v){values.set(k,String(v))},removeItem(k){values.delete(k)},clear(){values.clear()}}});
window.confirm=()=>true;
window.__fetchCalls=[];
window.__mockStatus='success';
window.__mockWrongSha=false;
window.__mockCommitFailure=false;
window.fetch=async function(url){
  const u=String(url);window.__fetchCalls.push(u);
  const sha='a'.repeat(40);
  if(u.includes('/commits?')&&window.__mockCommitFailure)return {ok:false,status:503,json:async()=>({})};
  if(u.includes('/commits?'))return {ok:true,json:async()=>[{sha,html_url:'https://github.com/skellyruno/test/commit/'+sha,commit:{message:'Fix test',committer:{date:'2026-11-09T14:34:00Z'}}}]};
  if(u.includes('/actions/runs?'))return {ok:true,json:async()=>({workflow_runs:[{head_sha:window.__mockWrongSha?'b'.repeat(40):sha,status:'completed',conclusion:window.__mockStatus,name:'Windows VST3',html_url:'https://github.com/skellyruno/test/actions/runs/123',created_at:'2026-11-09T14:34:00Z'}]})};
  if(u.includes('/releases?'))return {ok:false,status:404,json:async()=>({})};
  throw Error('Unexpected URL: '+u);
};
})();'''
with sync_playwright() as pl:
    launch={'executable_path':'/usr/bin/chromium'} if Path('/usr/bin/chromium').is_file() else {}
    browser=pl.chromium.launch(headless=True,args=['--no-sandbox'],**launch)
    page=browser.new_page(viewport={'width':1440,'height':960},device_scale_factor=1)
    errors=[]
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.evaluate(INIT)
    page.set_content(HTML,wait_until='domcontentloaded')
    # Keep the production auto-refresh enabled but postpone the next timer.
    # Explicit refresh behavior is exercised below without a competing repaint.
    page.evaluate('automationConfig().lastAttemptAt=new Date().toISOString();scheduleAutoSync()')
    assert page.locator('h1').first.inner_text()=='Overview'
    assert page.locator('.automation-strip').count()==1
    page.locator('#nav button[data-nav="control"]').click()
    assert page.locator('h1').first.inner_text()=='Control Center'
    assert page.locator('.control-role').count()==5
    page.evaluate("""() => {window.pywebview={api:{commerce_review_import:async()=>({ok:true,report:{schema:'skell-project-commerce-review-v1',source:'unsigned_local_report',age_seconds:10,fresh:true,status:'review',missing_tables:[],findings:{inbox_review:2},metrics:{customers:10,paid_orders:6,refunded_orders:1,pending_orders:3,active_devices:8,captured_net_usd_cents:11400},release_authorized:false}})}}}""")
    page.locator('[data-action=commerce-review-import]').click()
    page.locator('#commerce-review-panel [role=status]').wait_for()
    assert 'Review required' in page.locator('#commerce-review-panel').inner_text()
    assert 'inbox review: 2' in page.locator('#commerce-review-panel').inner_text()
    assert '$114.00' in page.locator('#commerce-review-panel').inner_text()
    assert page.evaluate("!JSON.stringify(data).includes('captured_net_usd_cents')")
    page.locator('[data-action=commerce-review-clear]').click()
    assert page.locator('#commerce-review-panel [role=status]').count()==0
    page.evaluate('delete window.pywebview')
    assert page.locator('#nav [aria-current="page"]').get_attribute('data-nav')=='control'
    assert page.locator('.control-project').count()==page.evaluate('data.projects.length')
    assert page.evaluate('data.projects.every(p=>!controlEvidence(p).candidate)')
    # Synthetic evidence exercises every strict gate, without altering the saved workspace.
    result=page.evaluate('''() => {const sha='a'.repeat(40),now=Date.now();const p={lastCommit:sha,ci:{source:'github',status:'passed',runSha:sha,checkedAt:new Date(now).toISOString()},validation:{status:'passed',details:'Tested '+sha},checklists:Object.fromEntries(CATEGORIES.map(c=>[c,[{done:true,evidence:'recorded QA'}]]))};const good=controlEvidence(p,now).candidate;p.ci.source='manual';const manual=controlEvidence(p,now).candidate;p.ci.source='github';p.ci.checkedAt=new Date(now-86400001).toISOString();const old=controlEvidence(p,now).candidate;p.ci.checkedAt=new Date(now).toISOString();p.validation.details='No commit';const wrongHost=controlEvidence(p,now).candidate;p.validation.details=sha;p.checklists[CATEGORIES[0]]=[];const missing=controlEvidence(p,now).candidate;return {good,manual,old,wrongHost,missing};}''')
    assert result=={'good':True,'manual':False,'old':False,'wrongHost':False,'missing':False},result
    result=page.evaluate('''() => {
      const sha='a'.repeat(40), now=Date.now();
      const p={repoUrl:'https://github.com/skellyruno/test',lastCommit:sha,ci:{source:'github',status:'passed',runSha:sha,checkedAt:new Date(now).toISOString(),runUrl:'https://github.com/skellyruno/test/actions/runs/123'},validation:{status:'passed',details:sha},checklists:Object.fromEntries(CATEGORIES.map(c=>[c,[{done:true,evidence:'recorded QA'}]]))};
      const v={product:'b'.repeat(32),version:'1.2.3',artifact:'456',key_id:'7',object_id:'fixture',tier:'Free'};
      const ok=reviewMetadata(p,v);
      p.ci.runUrl='https://github.com/other/test/actions/runs/123';
      let rejected=false;try{reviewMetadata(p,v)}catch{rejected=true}
      return {ok,rejected};
    }''')
    assert result['ok']['run']==123 and result['ok']['artifact']==456 and result['ok']['free'] is True and result['rejected']
    # Exercise the actual modal, bridge handoff and persisted unsigned receipt
    # with a synthetic native response. No signer or package is contacted.
    page.evaluate('''() => {
      window.__reviewOriginal=JSON.parse(JSON.stringify(data.projects[0]));
      const p=data.projects[0],sha='a'.repeat(40),now=Date.now();
      p.repoUrl='https://github.com/skellyruno/test';p.lastCommit=sha;
      p.ci={source:'github',status:'passed',runSha:sha,checkedAt:new Date(now).toISOString(),runUrl:'https://github.com/skellyruno/test/actions/runs/123'};
      p.validation={status:'passed',details:'Host tested '+sha};
      p.checklists=Object.fromEntries(CATEGORIES.map(c=>[c,[{done:true,evidence:'recorded QA'}]]));
      p.checklists['Release readiness'].push({label:'Publish signed-off release and assets',done:false,evidence:''});
      window.pywebview={api:{release_review:async(meta)=>{window.__reviewRequest=meta;const digest='c'.repeat(64);return {ok:true,status:'unsigned_review_only',digest,filename:'skell-release-review-'+digest+'.json'}}}};
      render();
    }''')
    page.locator('[data-action=release-review]').first.click()
    page.locator('[name=product]').fill('b'*32)
    page.locator('[name=version]').fill('1.2.3')
    page.locator('[name=artifact]').fill('456')
    page.locator('[name=key_id]').fill('7')
    page.locator('[name=object_id]').fill('fixture')
    captures=ROOT/'artifacts'/'ui';captures.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(captures/'commercial-review-form.png'))
    page.locator('form[data-form=release-review] [type=submit]').click()
    page.locator('.control-review-receipt').first.wait_for()
    assert page.evaluate('window.__reviewRequest.artifact')==456
    assert page.evaluate('data.projects[0].releaseReview.status')=='unsigned_review_only'
    page.evaluate('''() => {
      window.__statusState='withdrawn';
      window.pywebview.api.release_status_import=async digest=>({ok:true,review_digest:digest,state:window.__statusState,reason:'security',issued_at:Math.floor(Date.now()/1000),decision:'d'.repeat(64),manifest_sha256:'e'.repeat(64)});
    }''')
    page.locator('[data-action=release-status-import]').first.click()
    page.wait_for_function("data.projects[0].releaseReview.authorityStatus?.state==='withdrawn'")
    page.evaluate("window.__statusState='published'")
    page.locator('[data-action=release-status-import]').first.click()
    page.wait_for_function("document.getElementById('toast').textContent.includes('conflicting status rejected')")
    assert page.evaluate("data.projects[0].releaseReview.authorityStatus.state")== 'withdrawn'
    page.locator('.control-review-receipt').first.scroll_into_view_if_needed()
    page.screenshot(path=str(captures/'commercial-review-receipt.png'))
    page.screenshot(path=str(captures/'commercial-withdrawn-status.png'))
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    page.locator('.control-review-receipt').first.scroll_into_view_if_needed()
    page.screenshot(path=str(captures/'commercial-review-mobile.png'))
    page.evaluate('''() => {data.projects[0]=window.__reviewOriginal;delete window.pywebview;persist();render()}''')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    page.locator('#nav button[data-nav="control"]').click()
    captures=ROOT/'artifacts'/'ui';captures.mkdir(parents=True,exist_ok=True)
    assert page.locator('.control-stats').evaluate('(el)=>getComputedStyle(el).gridTemplateColumns.split(" ").length')==2
    page.screenshot(path=str(captures/'control-mobile.png'))
    page.locator('.control-queue').scroll_into_view_if_needed()
    page.screenshot(path=str(captures/'control-mobile-triage.png'))
    page.evaluate('window.scrollTo(0,0)')
    page.set_viewport_size({'width':1440,'height':960})
    page.screenshot(path=str(captures/'control-desktop.png'))
    page.locator('.control-roles').scroll_into_view_if_needed()
    page.screenshot(path=str(captures/'control-desktop-roles.png'))
    page.locator('button[data-nav="overview"]').click()
    page.locator('button[data-nav="settings"]').last.click()
    assert page.locator('h1').first.inner_text()=='Data & settings'
    assert page.locator('[data-auto-setting="enabled"]').is_checked()
    # disable auto during deterministic tests
    page.locator('[data-auto-setting="enabled"]').uncheck()
    assert page.evaluate('automationConfig().enabled') is False
    page.locator('[data-auto-setting="scope"]').select_option('all')
    assert page.locator('[data-auto-setting="intervalMinutes"]').input_value()=='60'
    page.locator('[data-auto-setting="scope"]').select_option('priority')
    page.locator('[data-auto-setting="intervalMinutes"]').select_option('30')
    assert page.evaluate('automationConfig().intervalMinutes')==30
    # manual snapshot
    page.locator('[data-action="snapshot-now"]').click()
    assert page.locator('.recovery-item').count()>=1
    # modify user's task; verify github update does not overwrite this
    page.evaluate('''() => {data.projects[0].task="CUSTOM MANUAL PLAN KEEP THIS"; persist()}''')
    result=page.evaluate('''async () => await runRefresh({scope:'priority'})''')
    print('Manual refresh:',result)
    assert result['ok']>0
    assert page.evaluate('data.projects[0].task')=='CUSTOM MANUAL PLAN KEEP THIS'
    assert page.evaluate('data.projects[0].ci.source')=='github'
    assert page.evaluate('data.projects[0].ci.status')=='passed'
    assert page.evaluate('data.projects[0].lastCommit')=='a'*40
    assert page.evaluate('data.projects[0].ci.runSha')=='a'*40
    initial_history=page.evaluate('data.projects[0].buildHistory.length')
    result2=page.evaluate('''async () => await runRefresh({scope:'priority'})''')
    assert result2['changed']==0, result2
    assert page.evaluate('data.projects[0].buildHistory.length')==initial_history
    # confirm no release lookup in automatic mode
    page.evaluate('window.__fetchCalls.length=0')
    autoresult=page.evaluate('''async () => {automationConfig().enabled=true;return await runRefresh({automatic:true,scope:'priority'})}''')
    assert autoresult['ok']>0
    assert page.evaluate('window.__fetchCalls.every(url => !url.includes("/releases?"))')
    # A success on another SHA (or an unavailable commit endpoint) is NEVER a verified pass.
    page.evaluate('window.__mockWrongSha=true')
    result_stale=page.evaluate('''async () => await runRefresh({scope:'priority'})''')
    assert result_stale['ok']>0
    assert page.evaluate('data.projects[0].ci.status')=='stale'
    assert page.evaluate('releaseReady(data.projects[0])') is False
    page.evaluate('window.__mockWrongSha=false;window.__mockCommitFailure=true')
    result_unknown=page.evaluate('''async () => await runRefresh({scope:'priority'})''')
    assert result_unknown['partial']>0
    assert page.evaluate('data.projects[0].ci.status')=='unknown'
    assert page.evaluate('releaseReady(data.projects[0])') is False
    page.evaluate('window.__mockCommitFailure=false')
    # transition failure, triggers alert
    page.evaluate('window.__mockStatus="failure"')
    failedresult=page.evaluate('''async () => await runRefresh({scope:'priority'})''')
    assert failedresult['alerts'],failedresult
    assert page.evaluate('data.projects[0].ci.status')=='failed'
    # manual saved notes survive reload (simulated same context)
    assert page.evaluate('JSON.parse(localStorage.getItem(STORAGE_KEY)).projects[0].task')=='CUSTOM MANUAL PLAN KEEP THIS'
    # snapshot restoration from saved original state should recover initial plan
    page.locator('button[data-nav="settings"]').last.click()
    page.locator('[data-action="restore-snapshot"]').first.click()
    assert page.evaluate('data.projects[0].task')!='CUSTOM MANUAL PLAN KEEP THIS'
    # mobile layout
    page.set_viewport_size({'width':390,'height':844})
    page.locator('button[data-nav="overview"]').first.click()
    page.wait_for_timeout(150)
    geometry=page.evaluate('''() => ({scroll:document.documentElement.scrollWidth, viewport:window.innerWidth})''')
    print('Mobile geometry:',geometry)
    assert geometry['scroll']<=geometry['viewport']+2,geometry
    page.screenshot(path=str(ROOT/'screenshot_mobile.png'),full_page=True)
    page.set_viewport_size({'width':1440,'height':900})
    page.locator('button[data-nav="settings"]').last.click()
    page.screenshot(path=str(ROOT/'screenshot_automation.png'),full_page=True)
    print('Page errors:',errors)
    assert not errors,errors
    browser.close()
print('ALL BROWSER TESTS PASSED')
