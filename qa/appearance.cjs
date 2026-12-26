const {chromium}=require(process.env.KSL_PLAYWRIGHT||'playwright')
const assert=require('node:assert/strict')
const os=require('node:os')
os.setPriority(os.constants.priority.PRIORITY_BELOW_NORMAL)
const u=process.env.KSL_URL||'http://127.0.0.1:18768'
assert(/^http:\/\/127\.0\.0\.1:\d{4,5}$/.test(u))
;(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--no-first-run','--disable-extensions','--disable-sync','--disable-background-networking','--disable-gpu','--mute-audio']})
 try{
   const page=await browser.newPage({viewport:{width:1400,height:930},locale:'zh-CN',reducedMotion:'reduce',timezoneId:'Asia/Shanghai'})
   const problems=[]
   page.on('pageerror',e=>problems.push(e.message))
   page.on('console',m=>{if(m.type()==='error')problems.push(m.text().slice(0,120))})
   await page.route('**/*',r=>{
    const req=r.request()
    if(req.url().startsWith(u+'/')&&(req.method()==='GET'||req.url()===u+'/api/appearance'))return r.continue()
    problems.push('Unexpected external request or write')
    return r.abort()
   })
   const api=route=>page.evaluate(async r=>(await fetch('/api/'+r,{headers:{'X-Kaisailu':document.querySelector('meta[name=kaisailu]').content}})).json(),route)
   const l=s=>page.locator(s).first()
   const click=(a,id,where='')=>l(where+' [data-act="'+a+'"]'+(id?'[data-id="'+id+'"]':'')).click()
   page.setDefaultTimeout(7200)
   await page.goto(u+'/#today')
   await l('.hero').waitFor()
   const env=await api('status')
   assert(env.offline&&!env.tray)
   const before=await api('board'),skin=await api('appearance')
   assert.equal(before.profile.school_name,'示例大学')
   assert.equal((await api('settings')).version,'1.3.0')
   const goto=async target=>{
     await page.evaluate(t=>{location.hash=t},target)
     await page.waitForFunction(t=>document.querySelector('#page').dataset.page===t&&!document.querySelector('#content .busy'),target)
   }
   const testWidths=async part=>{
     for(const width of [320,360,390,440,520,681,768,852,905,1030,1190,1312,1440,1836]){
      await page.setViewportSize({width,height:896})
      const info=await page.evaluate(()=>{
       const clipped=[...document.querySelectorAll('.hero h2,.hero p,.date-row b,.theme-option,.focus-date,.hero .btn,.art-list .simple-row,.section-head h2')].filter(n=>n.clientWidth&&n.scrollWidth>n.clientWidth+2).map(x=>x.className)
       const stacked=[...document.querySelectorAll('.date-row')].some(x=>x.clientWidth<140)
       const root=document.documentElement
       const d=document.querySelector('#sheet[open]')
       return [root.scrollWidth-innerWidth,clipped,stacked,d?d.scrollWidth-d.clientWidth:0]
      })
      assert(info[0]<=1&&!info[1].length&&!info[2]&&info[3]<=1,part+' '+width+' '+JSON.stringify(info))
     }
   }
   for(const name of ['folio','carbon']){
     await goto('today')
     if((await api('appearance')).skin!==name)await click('skin',name,'#top')
     await page.waitForFunction(n=>document.documentElement.dataset.skin===n,name)
     await page.reload();await l('.hero').waitFor()
     assert.equal(await l('html').getAttribute('data-skin'),name)
     await testWidths('today')
     await l('.hero-cta').click()
     await l('#sheet .answer-card').waitFor()
     await testWidths('details')
     await click('tab','works')
     await testWidths('examples')
     await page.keyboard.press('Escape')
     await goto('settings');await click('setTab','look')
     await l('.theme-options').waitFor()
     await testWidths('appearance')
     assert.equal(await l('.theme-option[aria-pressed=true]').getAttribute('data-id'),name)
     console.log('PASS',name,'14 widths x 4 views, including restart')
   }
   if(!Object.keys(skin.covers).length){
      const id=before.events.find(x=>x.key==='air-photo').key
      await click('choosePoster')
      await l('form[data-form=poster] select').selectOption(id)
      const buf=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=80;c.height=56;return c.toDataURL('image/png').split(',')[1]})
      await l('form[data-form=poster] input[type=file]').setInputFiles({name:'public-sample.png',mimeType:'image/png',buffer:Buffer.from(buf,'base64')})
      await l('#newPoster img').waitFor()
      await l('[name=caption]').fill('<test> &  <title>')
      await l('form[data-form=poster] button[type=submit]').click()
      await l('.art-list img').waitFor()
      assert.equal(await l('.art-list small').innerText(),'<test> & <title>')
      await click('removePoster',id)
      await page.locator('#confirm [value=yes]').click()
      await l('.art-list img').waitFor({state:'detached'})
      assert.deepEqual((await api('appearance')).covers,{})
      console.log('PASS metadata reset, escaping, add and remove')
   }else{
      assert.equal(await page.locator('.art-list .simple-row').count(),Object.keys(skin.covers).length)
      assert.deepEqual((await api('appearance')).covers,skin.covers)
   }
   if((await api('appearance')).skin!==skin.skin)await click('skin',skin.skin,'.theme-options')
   await page.waitForFunction(n=>document.documentElement.dataset.skin===n,skin.skin)
   const after=await api('board')
   for(const k of ['profile','projects','plans'])assert.deepEqual(after[k],before[k])
   assert.deepEqual(problems,[])
   console.log('PASS data unchanged and network local only')
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);console.error(e.stack?.split('\n').slice(1,3).join(' '));process.exitCode=1})
