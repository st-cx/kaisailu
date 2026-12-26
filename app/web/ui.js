import {icon as I} from './icons.js'
import {installAlbum,updateAlbum,current as album,picture,preparePhoto} from './album.js'
const $=(sel,root=document)=>root.querySelector(sel)
const $$=(sel,root=document)=>[...root.querySelectorAll(sel)]
const el=id=>document.getElementById(id)
const h=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const tag=(value,cls='')=>`<span class="tag ${cls}">${h(value)}</span>`
const clean=s=>String(s??'').toLowerCase().normalize('NFKC').replace(/[\s\p{P}\p{S}_]/gu,'')
const token=$('meta[name=kaisailu]').content
const DAYS='日一二三四五六'
const routes={today:['今天','calendar'],events:['赛事库','compass'],plans:['我的备赛','flag'],projects:['项目库','folder'],
 inbox:['提醒','bell'],sources:['信息来源','scan'],settings:['设置','settings']}
const state={page:'today',filter:'建议关注',query:'',scope:'全部',order:'personal',max:27,projectLimit:30,projectQuery:'',projectType:'全部',
  month:null,day:'',tab:'verdict',key:'',setting:'profile',sourceTab:'monitor',sourceQuery:'',sourceKind:'全部',noticeType:'全部',sourcePage:30,
  homePick:'全部',allDates:false,history:[],scroll:{},pending:new Map(),modal:null,drawer:null,taskMode:'进行中'}
let board={},status={},settings={},registry={},articles=[],inbox={},entry=null,detail=null
let noticeTimer,renderId=0,viewSeq=0,scheduled=0,refreshing=false
const wait=t=>new Promise(r=>setTimeout(r,t))
const eventBy=id=>board.events?.find(e=>e.key===id)
const labelBy=id=>eventBy(id)?.short||id||''
const date=(v)=>new Date((typeof v==='number'?v*1000:Date.parse(v))+28800000)
const dayString=dt=>dt.toISOString().slice(0,10)
const now=()=>date(status.now||board.now||Date.now()/1000)
const today=()=>dayString(now())
const dayText=(s,full=false)=>{if(!s)return '待核实';s=String(s).slice(0,10);return `${full?s.slice(0,4)+' 年 ':''}${Number(s.slice(5,7))} 月 ${Number(s.slice(8,10))} 日`}
const stamp=(v,short=true)=>{if(!v)return '尚无记录';const s=date(v).toISOString();return (short?s.slice(5,10):s.slice(0,10))+' '+s.slice(11,16)}
const ago=v=>{if(!v)return '未核对';let s=(status.now||Date.now()/1000)-v;return s<60?'刚刚':s<3600?Math.floor(s/60)+' 分钟前':s<86400?Math.floor(s/3600)+' 小时前':stamp(v)}
const bytes=n=>n>1048576?(n/1048576).toFixed(1)+' MB':n>1024?Math.round(n/1024)+' KB':n+' B'
const displayTime=d=>d?.display_deadline||d?.deadline||''
const dueDay=d=>displayTime(d).slice(0,10)
const dayGap=d=>d.days===0?'今天截止':d.days===1?'明天截止':d.days>1?d.days+' 天后':d.days<0?'已过期':'日期待核'
const ids=o=>Object.entries(o||{})
const opt=(map,selected)=>ids(map).map(([k,v])=>`<option value="${h(k)}" ${String(k)===String(selected)?'selected':''}>${h(v)}</option>`).join('')
const pairs=arr=>Object.fromEntries(arr.map(x=>[x,x]))
const check=v=>v?'checked':''
const available=d=>!!d.available
const color=d=>({open:'ready',conditional:'ready',missing:'neutral',upcoming:'neutral',review:'caution',personal:'neutral',today:'caution',ineligible:'denied',changed:'caution'})[d.state]||''
const button=(a,label,icon='',cls='btn',id='',extra='')=>`<button type="button" class="${cls}" data-act="${a}" data-id="${h(id)}" ${extra}>${icon?I(icon,17):''}${label}</button>`
const iconBtn=(a,label,ic,id='',extra='')=>button(a,'',ic,'iconbtn',id,`title="${h(label)}" aria-label="${h(label)}" ${extra}`)
const arrow=(label)=>h(label)+I('arrow',17)
const nav=(page,label,cls='link')=>button('nav',label,'',cls,page)
const blockedHosts=(document.querySelector('meta[name="blocked-hosts"]')?.content||'').split(',').filter(Boolean)
const link=(url,label,cls='link')=>{
 try{const u=new URL(url);if(!['http:','https:'].includes(u.protocol)||u.username||u.password||blockedHosts.some(x=>u.hostname===x||u.hostname.endsWith('.'+x)))return ''
 return `<a class="${cls}" target="_blank" rel="noopener noreferrer" href="${h(u.href)}">${h(label)}${I('external',14)}</a>`}catch{return ''}
}
const domain=url=>{try{return new URL(url).hostname.replace(/^www\./,'')}catch{return ''}}
const actions=(...args)=>`<div class="actions">${args.filter(Boolean).join('')}</div>`
const empty=(title,caption,action='',ic='compass')=>`<div class="empty"><span class="tile">${I(ic,25)}</span><h3>${h(title)}</h3><p>${h(caption)}</p>${action}</div>`
const note=(s,kind='')=>`<div class="note ${kind}">${I(kind==='warn'?'alert':kind==='ok'?'check':'info',17)}<span>${s}</span></div>`
const section=(title,action='',caption='')=>`<div class="section-head"><div><h2>${title}</h2>${caption?`<p>${caption}</p>`:''}</div>${action}</div>`
const tabs=(items,type,selected,cls='tabs')=>`<div class="${cls}">${ids(items).map(([k,v])=>button(type,h(v),'',k===selected?'on':'',k,`aria-pressed="${k===selected}"`)).join('')}</div>`
const pageData=(form)=>Object.fromEntries(new FormData(form))
function skeleton(){return '<div class="busy" role="status"><span class="spin"></span>正在读取本机数据…</div>'}
function tell(s,type='ok',duration=3400){
 const e=el('snack');clearTimeout(noticeTimer);e.innerHTML=I(type==='error'?'alert':'check',19)+`<span>${h(s)}</span>`;e.className='show '+type
 ;(topDialog()||document.body).append(e)
 noticeTimer=setTimeout(()=>{e.className=''},duration)
}
function topDialog(){return ['confirm','modal','sheet'].map(el).find(d=>d.open)}
function syncSnack(){(topDialog()||document.body).append(el('snack')||savedSnack)}
const savedSnack=el('snack')
function close(which='modal'){
 const e=el(which)
 if(e.open)e.close()
 if(which==='modal'){state.modal=null;entry=null}
 if(which==='sheet'){viewSeq++;state.key='';detail=null}
 document.body.classList.toggle('locked',!!topDialog());syncSnack()
}
function pop(which,html,mode=''){
 const e=el(which)
 const snack=el('snack')
 if(snack&&e.contains(snack))document.body.append(snack)
 e.className=mode;e.innerHTML=html
 if(!e.open)e.showModal()
 document.body.classList.add('locked')
 e.scrollTop=0
 syncSnack()
 const focus=e.querySelector('[autofocus]')
 if(focus)focus.focus({preventScroll:true})
}
function head(title,caption='',which='modal'){
 return `<div class="dialog-title"><div><h2>${h(title)}</h2>${caption?`<p>${h(caption)}</p>`:''}</div>${iconBtn('close','关闭','x',which)}</div>`
}
function modal(title,html,caption='',cls=''){pop('modal',head(title,caption)+`<div class="modal-body">${html}</div>`,cls)}
function confirmChoice(title,text,ok='确认',danger=false){
 const element=el('confirm')
 pop('confirm',head(title,'','confirm')+`<div class="modal-body"><p class="leading">${h(text)}</p><form method="dialog" class="actions end"><button value="cancel" class="btn" autofocus>取消</button><button value="yes" class="btn ${danger?'danger':'primary'}">${h(ok)}</button></form></div>`,'choice')
 element.returnValue=''
 return new Promise(resolve=>element.addEventListener('close',()=>{syncSnack();resolve(element.returnValue==='yes')},{once:true}))
}
async function request(path,data=null,format='json',raw=false){
 const opts={headers:{'X-Kaisailu':token},cache:'no-store'}
 if(data!==null){
  opts.method='POST'
  opts.headers['Content-Type']=raw?'application/octet-stream':'application/json'
  opts.body=raw?data:JSON.stringify(data)
 }
 const r=await fetch('/api/'+path,opts).catch(()=>{throw Error('本机服务已断开，请重新运行开赛路')})
 if(!r.ok){
  let msg=await r.json().catch(()=>({}))
  if(r.status===409&&state.key)showEvent(state.key,state.tab,true)
  throw Error(msg.error||'操作没有完成，请重试')
 }
 return format==='blob'?r.blob():r.json()
}
async function runJob(id,done,caption='正在后台处理',fail=null){
 if(!id)return
 state.pending.set(id,{caption,done,fail});updateLive()
 try{
  let delay=240
  for(let i=0;i<320;i++){
   const j=await request('job?id='+encodeURIComponent(id))
   if(j.state==='done'){await done?.(j.result);return j.result}
   if(['cancelled','failed'].includes(j.state))throw Error(j.message||'任务未完成')
   await wait(delay);delay=Math.min(2600,Math.round(delay*1.32))
  }
  tell('任务已排队，可在「信息来源」查看')
 }catch(e){if(fail)fail(e);else tell(e.message,'error',5000)}
 finally{state.pending.delete(id);updateLive();tick(true)}
}
async function download(path,filename){
 const blob=await request(path,null,'blob')
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=filename;a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
function tile(name,size=20){return `<span class="tile">${I(name,size)}</span>`}
function emblem(d,small=20){
 const txt=d?.short||d?.name||''
 const kind={practice:'pen',software:'code',hardware:'cube',research:'chart',photo:'camera',design:'pen',business:'chart',other:'box'}
 const ic=kind[d?.kind]||(/摄影|影像|照片/.test(txt)?'camera':/建模|数学|统计|数据/.test(txt)?'chart':/设计|插画|创意奖|艺术/.test(txt)?'pen':/软件|计算机|程序|代码|人工智能|ICPC|hacks/i.test(txt)?'code':/电商|创业|商务|三创/.test(txt)?'cube':/气候|节能|环境/.test(txt)?'leaf':'award')
 return tile(ic,small)
}

function preview(id,large=false){
 return `<event-preview aria-hidden="true" class="${large?'plate':'rowpic'}" data-key="${h(id)}"></event-preview>`
}
function printFor(d){
 const t=[d?.short,d?.category].join(' ')
 if(/航空|航展|航天|飞机/.test(t))return 'flight'
 if(/摄影|影像|照片/.test(t))return 'lens'
 if(/分析|数据|建模|数学|统计|物理/.test(t))return 'graph'
 if(/软件|计算机|程序|代码|智能|开发|ICPC|hacks|swift/i.test(t))return 'code'
 return 'folio'
}
function coverArt(d,key=d?.key){
 if(picture(key))return preview(key,true)
 return `<svg class="plate print" viewBox="0 0 480 330" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><use href="/prints.svg#${printFor(d)}"></use></svg>`
}
function appearanceForm(){
 const p=album()
 const skins=[['carbon','暗房','炭黑 · 琥珀色'],['folio','画报','酒红 · 暖纸色']]
 const rows=ids(p.covers)
 return `<div class="theme-options">${skins.map(([key,name,sub])=>
  button('skin',`<span class="sample ${key}" aria-hidden="true"><i></i><i></i><i></i></span><span><b>${name}</b><small>${sub}</small></span>${p.skin===key?I('check',17):''}`,'','theme-option',key,`aria-pressed="${key===p.skin}"`)).join('')}</div>
  <div class="block">${section('赛事封面',button('choosePoster','选择图片','camera'))}
  ${toggle('photos','显示自选封面','关闭后显示内置插画，已保存的图片仍会保留。',p.show,'data-change="pictures"')}
  <p class="hint">仅保存缩小后的本机预览。图片随本机数据备份，不会传给模型，也不包含在项目导出里。</p>
  <div class="art-list">${rows.map(([id,row])=>`<div class="simple-row"><span>${preview(id)}<span>${h(labelBy(id))}<small>${h(row.caption)}</small></span></span>
   <div class="actions">${button('choosePoster','更换','','link',id)}${iconBtn('removePoster','移除封面','trash',id)}</div></div>`).join('')}</div></div>`
}
function editPoster(id){
 const list=board.events.map(d=>`<option value="${h(d.key)}" ${id===d.key?'selected':''}>${h(d.short)}</option>`).join('')
 modal('本机封面',`<form data-form="poster" class="local-form">
   ${field('比赛',`<select name="event" required>${list}</select>`)}
   ${field('照片',`<input name="image" required type="file" accept="image/jpeg,image/png,image/webp" data-change="poster">`,'建议用横图。支持 JPG、PNG、WebP，单张最多 40 MB。')}
   <div id="newPoster" class="poster-frame" hidden></div>
   ${field('图片说明（可选）',`<input name="caption" maxlength="40" value="${h(album().covers[id]?.caption||'')}" placeholder="地点、日期或作品名">`)}
   <div class="actions end">${button('close','取消')}<button class="btn primary" type="submit">保存封面</button></div></form>`,'这张照片只在开赛路里显示，原图保持不变。')
}
function syncAppearance(){
 shell()
 if(state.page==='settings'&&state.setting==='look')el('settingsForm').innerHTML=appearanceForm()
 if(state.page==='today')el('content').innerHTML=todayView()
 if(state.page==='events')el('eventResults').innerHTML=eventResults()
 if(el('sheet').open&&detail)renderEvent(el('sheet').scrollTop)
}
async function chooseSkin(skin,show=album().show){
 if(skin===album().skin&&show===album().show)return
 await updateAlbum({op:'theme',skin,show})
 syncAppearance()
}

function builtInSearch(){return `<button class="search-launch" type="button" data-act="search" aria-label="搜索比赛和项目" aria-keyshortcuts="Control+k Meta+k">${I('search',17)}<span>搜索比赛、项目</span><kbd>Ctrl&nbsp; K</kbd></button>`}
function brand(){return `<a href="#today" class="brand"><img src="/mark.svg" alt="" width="31" height="31"><b>开赛路</b></a>`}
function shell(){
 const item=(p)=>`<a class="navitem ${p===state.page?'current':''}" href="#${p}" title="${routes[p][0]}" ${p===state.page?'aria-current="page"':''}>${I(routes[p][1],19)}<span>${routes[p][0]}</span>${p==='plans'&&board.stats.watched?`<small>${board.stats.watched}</small>`:p==='inbox'?'<small data-unread hidden></small>':''}</a>`
 const p=board.profile
 el('side').innerHTML=`${brand()}<nav class="main-nav" aria-label="备赛导航">
   ${['today','events','plans','projects','inbox'].map(item).join('')}<hr>
   ${['sources','settings'].map(item).join('')}</nav>
   <div class="side-foot">
    <button data-act="nav" data-id="sources" class="live"><span class="pulse" data-pulse></span><span data-live>本机运行中</span>${I('right',13)}</button>
    <button class="identity" data-act="settings" data-id="profile">
     <span class="avatar">${I(p.school_name?'school':'user',19)}</span>
     <span><b>${h(p.school_name||'参赛档案')}</b><small>${h(p.major||p.level||'填写个人资料')}</small></span>${I('edit',15)}
    </button>
   </div>`
 el('bottom').innerHTML=['today','events','plans','projects'].map(item).join('')+button('more','<span>更多</span>','more','navitem '+(['inbox','settings','sources'].includes(state.page)?'current':''))
 const t=routes[state.page][0],dt=now()
 document.title=t+' · 开赛路'
 el('page').dataset.page=state.page
 el('top').innerHTML=`<div class="page-name"><h1>${t}</h1>${state.page==='today'?`<time datetime="${today()}">${dt.getUTCMonth()+1}月${dt.getUTCDate()}日<span>星期${DAYS[dt.getUTCDay()]}</span></time>`:''}</div>
 <div class="head-actions">${builtInSearch()}${album().skin==='carbon'?iconBtn('skin','切换到画报','sun','folio'):iconBtn('skin','切换到暗房','moon','carbon')}<button class="headbell" data-act="nav" data-id="inbox" aria-label="查看提醒">${I('bell',20)}<i data-indicator hidden></i></button></div>`
 updateLive()
}
function updateLive(){
 const x=status.activity||{},q=status.queued||0
 const busy=!!x.title||!!state.pending.size
 const paused=status.pause>status.now||!status.auto
 $$('[data-live]').forEach(e=>{e.textContent=busy?(JOB[x.kind]||[...state.pending.values()][0]?.caption||'后台处理'):paused?'采集已暂停':status.reason?'后台待机':'本机运行中';e.title=x.title||status.reason||'后台服务已就绪'})
 $$('[data-pulse]').forEach(e=>e.className='pulse '+(busy?'working':paused?'paused':''))
 $$('[data-unread]').forEach(e=>{e.hidden=!status.unread;e.textContent=status.unread||''})
 $$('[data-indicator]').forEach(e=>e.hidden=!status.unread)
 $$('[data-activity]').forEach(e=>e.textContent=x.title||(status.reason||'后台待机')+(q?' · 等待 '+q+' 项':''))
}
const JOB={collect:'正在核对来源',read:'正在读取公告',ai:'正在分析',backup:'正在备份',models:'正在读取模型',probe:'正在测试路由',import:'正在解析材料',scan:'正在整理项目',discover:'匹配历史项目'}


function highlighted(){
 const active=board.plans.filter(p=>!p.inactive)
 const important=active.find(p=>p.changes.length)||active.find(p=>p.event===board.tasks[0]?.event)||active.find(p=>p.upcoming)||active[0]
 const focus=important?eventBy(important.event):board.events.find(d=>available(d)&&d.reuse_hint?.name)||board.events.find(available)||board.events.find(d=>['missing','upcoming','changed','review'].includes(d.state))
 const first=!important&&!board.profile.school_name&&!board.profile.level&&!board.profile.major
 return {important,focus,first}
}
const niceDate=s=>s?Number(s.slice(5,7))+'月'+Number(s.slice(8,10))+'日':'日期待核'
const shortDate=s=>s?s.slice(5,10).replace('-','.'):''
const reviewLabel=d=>d?.state==='conditional'&&d.unchecked?'待确认 '+d.unchecked+' 项':d?.label||''
function focusDate(focus,plan){
 const next=plan?.upcoming
 const due=next?.date||dueDay(focus)
 if(!due||plan?.changes.length||(!next?.date&&!focus?.available))return ''
 const stamp=next?.date?next.clock||'':focus.only?'时刻待核':displayTime(focus).slice(11,16)
 const caption=next?.date?'任务日期':focus.campus?'校内截止':focus.route==='sessions'?'缴费截止':focus.key.startsWith('lanqiao-')?'报名交件截止':['email','call','show'].includes(focus.route)||focus.tags?.includes('摄影')?'投稿截止':'报名截止'
 return `<button type="button" class="focus-date" data-act="jumpDate" data-id="${h(due)}" aria-label="在日历查看${h(dayText(due,true))}${h(stamp)}${caption}" title="在日历查看这一天"><span>${caption}</span><time datetime="${h(due)}" aria-label="${h(dayText(due,true))}">${h(shortDate(due))}</time>${stamp?`<span>${h(stamp)}</span>`:''}</button>`
}
function hero(){
 const {important:plan,focus:d,first}=highlighted()
 if(first||(!plan&&!d))return `<section class="hero welcome">
   ${coverArt()}<h2>${first?'填写参赛档案':'还没有核实过的报名通知'}</h2>
   <p>${first?'选好学校、专业和年级，就能按学籍核对报名条件。档案保存在这台电脑上。':'可以导入学校的报名通知，或查看后台正在检查的网站。'}</p>
   <div class="focus-actions">${first?button('profileQuick','填写参赛档案','','btn primary hero-cta'):button('addNotice','导入通知','plus','btn primary hero-cta')}${nav('sources','查看采集进度','link')}</div>
 </section>`
 const changed=!!plan?.changes.length,next=plan?.upcoming,id=plan?.event||d.key
 const title=changed?plan.name:next?.name||plan?.name||d.short
 const info={
  'air-photo':'从航展原片里选 1–8 幅或组。\n每张至少 5 MB，长边至少 4000 像素。',
  'air-expo':'初投用 1000–3000 像素的小图，入展后要交保留完整 EXIF 的大图。',
  'lanqiao-visual':'交互或信息图，每件 300 元。先核作品授权，再交设计稿和源文件。',
  'lanqiao-model':'报名免费。先确认能否用 MWORKS 联调控制算法和至少三个专业领域的模型。',
  'data-gd':'联系同校队员和在职老师。先报名，之后再交研究报告。',
  'global-cosmo':'旧项目只作参考，核心功能须在赛期内完成。\n保留代码提交记录，方便核实开发时间。',
  'global-sony-single':'先查拍摄年份，再选一张能独立讲故事的照片。',
  'mati-undergrad':'每场 300 元，开赛前一小时停止报名。可以先做一套限时题。',
  'guide-14':'先选定命题，准备初赛项目计划书。核心功能须在本届完成。',
  'guide-6':'找同校队友和指导老师，用一道往年题试试建模分工。',
  'guide-20':'确认学校备案和组队条件，再办校内入库和官网报名。'
 }
 const detail=plan?(changed?plan.changes[0].action:next?.detail||'本轮任务已完成，查看后续安排。'):d.available?(info[id]||d.guide||d.why):d.why
 const hint=d?.reuse_hint
 const label=changed?'规则有变化':plan?'下一项任务':reviewLabel(d)
 const meta=plan?plan.done+' / '+plan.total+' 已完成':d.available&&d.work?.need?'首轮约 '+d.work.need+' 小时':''
 const related=plan?`<div class="focus-related">${I('flag',16)}${h(next?plan.name:plan.status)}</div>`:
   d.available&&hint?.name?button('workFor',`<span>${h(hint.mode)}<i></i>${h(hint.name)}</span>${I('right',14)}`,'folder','focus-related',id):
   d.source?`<div class="focus-related">${I('file',16)}${h(d.source)}</div>`:''
 return `<section class="hero" aria-label="${plan?'备赛进度':'参赛条件'}">
   ${coverArt(d,id)}
   <div class="focus-info">
    ${focusDate(d,plan)}
    <div class="kicker"><span>${h(label)}</span>${meta?`<i></i><span class="time-cost">${h(meta)}</span>`:''}</div>
    <h2 class="${Array.from(title).length>17?'long':''}">${h(title)}</h2><p>${h(detail)}</p>${related}
   </div>
   ${picture(id)?.caption?`<span class="negative">${h(picture(id).caption)}</span>`:''}
   <div class="focus-actions">
    ${button(plan?'openPlan':'event',arrow(changed?'核对变更':plan?'查看清单':d.available?'查看参赛条件':'查看依据'),'','btn primary hero-cta',id)}
    ${!plan&&d.available?button('start','加入备赛','plus','btn plain',id):''}
   </div>
 </section>`
}
function schedule(){
 const dates=[]
 for(const key of board.soon){
  const x=eventBy(key)
  if(!x)continue
  dates.push({day:dueDay(x),title:x.short,caption:(x.campus?'校内 · ':'')+(x.only?'截止时刻待核':displayTime(x).slice(11,16)+' 截止'),key,only:x.only})
 }
 for(const t of board.tasks)if(t.date)dates.push({day:t.date,title:t.name,caption:[t.clock,t.contest].filter(Boolean).join(' · '),key:t.event,plan:true})
 const unique=new Set()
 return dates.filter(t=>{const id=t.day+t.title;if(unique.has(id))return false;unique.add(id);return true}).sort((a,b)=>a.day.localeCompare(b.day))
}
function calendar(){
 const dates=schedule(),current=today().slice(0,7),base=state.month||current
 const [y,m]=base.split('-').map(Number),offset=(new Date(Date.UTC(y,m-1,1)).getUTCDay()+6)%7
 const n=new Date(Date.UTC(y,m,0)).getUTCDate(),count=Math.ceil((n+offset)/7)*7
 const groups=new Map()
 for(const r of dates){
   if(!groups.has(r.day))groups.set(r.day,[])
   groups.get(r.day).push(r)
 }
 let cells=''
 for(let i=0;i<count;i++){
   const dt=new Date(Date.UTC(y,m-1,i-offset+1)),ds=dayString(dt)
   const rows=groups.get(ds)||[],text=ds+' '+rows.map(x=>x.title).join('、')
   const cls=[ds===today()?'today':'',rows.length?'marked':'',ds===state.day?'selected':'',dt.getUTCMonth()+1!==m?'outside':''].join(' ')
   cells+=`<button data-act="day" data-id="${ds}" class="${cls}" aria-label="${h(text)}" title="${h(text)}" aria-pressed="${ds===state.day}" ${ds===today()?'aria-current="date"':''}><span>${dt.getUTCDate()}</span>${rows.length?'<i></i>':''}</button>`
 }
 const following=!state.day&&base===current
 const arranged=state.day?groups.get(state.day)||[]:dates.filter(x=>following?x.day>=today():x.day.startsWith(base))
 const rows=state.allDates?arranged:arranged.slice(0,4)
 return `<div class="cal-wrap">
   <div class="cal-top"><strong>${y} 年 ${m} 月</strong>${actions(iconBtn('month','上个月','left','-1'),button('month','今天','','cal-now','0','aria-label="回到今天"'),iconBtn('month','下个月','right','1'))}</div>
   <div class="cal-grid">${[...'一二三四五六日'].map(x=>`<small>${x}</small>`).join('')}${cells}</div>
  </div>
  <div class="date-head"><h3>${state.day?niceDate(state.day):following?'近日日程':'当月日程'}</h3>${state.day?button('day','清除日期','','link',''):''}</div>
  <div class="dated">${rows.length?rows.map(x=>`<button class="date-row" data-act="${x.plan?'openPlan':'event'}" data-id="${h(x.key)}">
   <time datetime="${h(x.day)}"><b>${h(shortDate(x.day))}</b><small>周${DAYS[date(x.day).getUTCDay()]}</small></time>
   <span><b>${h(x.title)}</b><small>${h(x.caption)}</small></span>
   </button>`).join(''):`<p class="hint">${state.day?'当天没有任务或已核实的截止时间。':'暂无待办或已核实的截止时间。'}</p>`}</div>
  ${arranged.length>4?button('showDates',state.allDates?'收起日程':'另有 '+(arranged.length-4)+' 项',state.allDates?'up':'down','link quiet'):''}`
}
function eventLine(d,home=false){
 const uncertain=['review','changed','watch'].includes(d.state)
 const when=dueDay(d),clock=d.only?'时刻待核':displayTime(d).slice(11,16)
 const dateLine=when?`<time datetime="${h(when)}">${h(shortDate(when))}</time><small>${h(uncertain?'原日期待核':d.campus?'校内优先':d.days!=null&&d.days>=0&&d.days<=7&&!d.only?dayGap(d):clock)}</small>`:'<small>日期待核</small>'
 const reuse=d.reuse_hint
 const sub=reuse?.name?[reuse.mode,reuse.name].join(' · '):d.reasons.find(x=>x.includes('可参考'))||d.reasons.find(x=>x.includes('兴趣')||x.includes('专业'))||d.tags.slice(0,3).join(' · ')||d.category
 const about=home?sub:[d.feed,d.route==='show'?'摄影展':d.route==='call'?'作品征集':d.category,d.edition||d.published,d.fee].filter(Boolean).join(' · ')
 return `<div class="event-line ${home?'home-line':''}"><button data-act="event" data-id="${h(d.key)}" class="row-main">
  ${home&&picture(d.key)?`<span class="tile">${preview(d.key)}</span>`:emblem(d)}<span class="row-text"><strong>${h(d.short)}</strong><small title="${h(about)}">${h(about)}</small></span>
  <span class="row-status" title="${h([d.label,d.check_hint&&'待确认项目：'+d.check_hint].filter(Boolean).join(' · '))}">${tag(reviewLabel(d),color(d))}</span>
  <span class="row-date ${!uncertain&&d.days!=null&&d.days>=0&&d.days<=7?'near':''}" title="${h(displayTime(d))}">${dateLine}</span></button>
   ${!home?iconBtn(d.active_plan?'openPlan':'start',d.active_plan?'已加入，查看备赛':'加入备赛',d.active_plan?'check':'plus',d.key):''}</div>`
}
function homeList(){
 let rows=board.events.filter(d=>available(d)||['missing','upcoming'].includes(d.state))
 if(state.homePick==='近期截止')rows=board.soon.map(eventBy).filter(Boolean)
 else if(state.homePick==='有作品')rows=rows.filter(d=>available(d)&&d.reuse_hint?.name&&!['仅供训练','仅借鉴'].includes(d.reuse_hint.mode))
 const selected=rows.slice(0,5)
 if(state.homePick==='全部'){
  const group=new Map(),picks=[]
  const {focus,first}=highlighted()
  if(!first&&rows.length>1)rows=rows.filter(d=>d.key!==focus?.key)
  for(const d of rows.filter(d=>available(d)&&d.reuse_hint?.name)){
   const media=d.tags.includes('摄影')?'摄影':d.category
   if((group.get(media)||0)>=2||picks.some(x=>x.reuse_hint.name===d.reuse_hint.name&&x.category===d.category))continue
   group.set(media,(group.get(media)||0)+1)
   picks.push(d)
   if(picks.length===4)break
  }
  const near=board.soon.map(eventBy).find(d=>d?.reuse_hint?.name&&d.days<=7&&!picks.includes(d)&&rows.includes(d))
  if(near)picks.push(near)
  selected.splice(0,5,...[...new Set([...picks,...rows])].slice(0,5))
 }
 const filters={'全部':'相关比赛','近期截止':'即将截止','有作品':'已有作品'}
 return `<div class="list-heading">${tabs(filters,'homefilter',state.homePick)}${nav('events','赛事库 '+I('arrow',15),'link quiet')}</div>
 <div class="rows home-rows">${selected.length?selected.map(x=>eventLine(x,true)).join(''):empty('暂无匹配的比赛','换一项筛选或添加项目。')}</div>`
}
function campusLeads(){
 if(!board.leads?.length)return ''
 return `<section class="panel new-leads">${section('待核实的通知',button('documents','全部通知 '+I('arrow',14),'','link quiet'))}
 ${board.leads.slice(0,3).map(r=>`<button class="article-row" data-act="article" data-id="${h(r.id)}">${tile(r.kind==='change'?'alert':'file',18)}
 <span><b>${h(r.name)}</b><small>${h([r.why,r.related,r.date].filter(Boolean).join(' · '))}</small></span>
 ${tag(!r.read?'仅读到标题':r.kind==='change'?'规则变动':'待查原文',r.kind==='change'?'caution':'neutral')}${I('right',16)}</button>`).join('')}</section>`
}
function todayView(){
 const p=board.profile,w=board.week
 const task=board.tasks[0]
 const right=task?`<section class="next-up">${section('下一项任务',nav('plans','计划 '+I('right',14)))}<button class="due-task" data-act="openPlan" data-id="${h(task.event)}">${I('flag')}<span><b>${h(task.name)}</b><small>${h(task.contest)} · ${niceDate(task.date)}</small></span></button></section>`:
  p.hours?`<button class="time-budget" data-act="settings" data-id="profile">${I('clock',16)}<span>${w?'未来七天可用':'每周备赛时间'}</span><strong>${w?durationText(w.total):p.hours+' 小时'}</strong>${I('right',14)}</button>`:''
 return `<div class="dashboard"><div class="dash-main">${hero()}<section id="homeList" aria-label="比赛">${homeList()}</section>${campusLeads()}</div>
   <aside class="dash-side" aria-label="日历和日程"><section id="calendar">${calendar()}</section>${right}</aside></div>`
}
function matching(x,q){const keyword=clean(q);return !keyword||clean(x.search+' '+x.name+' '+x.short+' '+x.category+' '+(x.reuse_hint?.name||'')).includes(keyword)}
function eventResults(){
 const q=state.query
 let list=board.events.filter(x=>matching(x,q))
 const scope=state.scope
 if(scope!=='全部')list=list.filter(d=>d.feed===scope)
 const label=state.filter
 const filters={'建议关注':d=>['open','conditional','missing','today','upcoming'].includes(d.state),'全部':()=>true,
 '有机会报名':d=>d.available,'有项目线索':d=>!!d.reuse_hint?.name&&d.available,'需组队':d=>d.needs_team&&d.available,
 '征稿与展览':d=>['show','call'].includes(d.route),'资格待补':d=>d.state==='missing','待核实':d=>['review','watch','changed','personal'].includes(d.state),
 '已截止':d=>d.state==='closed','条件不符':d=>['ineligible','other'].includes(d.state),'有评分依据':d=>d.has_rubric,'有获奖案例':d=>d.has_case}
 const names={'建议关注':'本届通知','全部':'全部','有机会报名':'符合条件或待确认','有项目线索':'关联项目','需组队':'需组队','征稿与展览':'征稿与展览','资格待补':'待补资料','待核实':'通知待核','已截止':'已截止','条件不符':'条件不符','有评分依据':'有评分依据','有获奖案例':'有获奖案例'}
 const counts=Object.fromEntries(ids(filters).map(([k,f])=>[k,names[k]+' '+list.filter(f).length]))
 const quick=['建议关注','有项目线索','资格待补','待核实','全部']
 const other=Object.fromEntries(ids(counts).filter(([k])=>!quick.includes(k)))
 list=list.filter(filters[label]||filters['全部'])
 if(state.order==='due')list.sort((a,b)=>(a.days>=0&&a.deadline?a.days:9999)-(b.days>=0&&b.deadline?b.days:9999))
 if(state.order==='recent')list.sort((a,b)=>b.published.localeCompare(a.published))
 if(state.order==='match')list.sort((a,b)=>b.score-a.score)
 const rows=list.slice(0,state.max)
 return `<div class="event-filters">${tabs(Object.fromEntries(quick.map(k=>[k,counts[k]])),'filter',label)}
  <select id="extraFilter" aria-label="其他筛选" class="${quick.includes(label)?'':'active'}">${opt({'':quick.includes(label)?'更多筛选':'清除筛选',...other},label)}</select></div>
  <div class="table-head"><span>赛事与届次</span><span>参赛条件</span><span>截止日期</span><span>备赛</span></div>
  <div class="rows">${rows.length?rows.map(x=>eventLine(x)).join(''):empty('没有找到相符的赛事',q?'试试赛事简称，或从官方通知导入。':'换一项筛选再试。',actions(button('resetEvents','重置筛选'),button('newsource','添加来源','plus','btn primary')))}</div>
  ${list.length>state.max?button('moreEvents','再看一些，剩余 '+(list.length-state.max)+' 项','down','btn wide later'):''}`
}
function searchField(id,placeholder,value=''){return `<label class="searchbar">${I('search')}<input type="search" id="${id}" autocomplete="off" placeholder="${h(placeholder)}" value="${h(value)}" aria-label="${h(placeholder)}"></label>`}
function eventsView(){
 return `<div class="toolbar">${searchField('eventQuery','赛事、方向或项目名',state.query)}
 <select id="scope" aria-label="范围">${opt({'全部':'所有范围','国内':'国内','国际':'国际','校内':'校内','自选':'自选'},state.scope)}</select>
 <select id="order" aria-label="排序">${opt({personal:'综合排序',due:'截止优先',match:'匹配程度',recent:'最新公告'},state.order)}</select>
 ${button('addNotice','导入通知','upload','btn primary')}</div>
 <section class="panel event-panel" id="eventResults">${eventResults()}</section>
 <p class="hint">收录 ${board.stats.total} 项，符合已核条件 ${board.stats.confirmed} 项，另有 ${board.stats.conditional} 项需自查。征稿与展览单独标注，学分认定请查学校目录。</p>`
}
function durationText(n){
 const t=Math.round(n),m=t%60,hours=Math.floor(t/60)
 return hours?hours+' 小时'+(m?' '+m+' 分':''):m+' 分钟'
}
function weekView(){
 const w=board.week
 if(!w||state.taskMode!=='进行中')return ''
 const selected=w.days.find(r=>r.date===state.workday)||w.days.find(r=>r.used)||w.days[0]
 return `<section class="panel week-view">${section('未来七天',button('settings','调整空闲时间','clock','link','profile'))}
 <p class="hint">可用 <b>${durationText(w.total)}</b>，建议投入 <b>${durationText(w.allocated)}</b>。多场比赛共享时间，优先安排较早的截止。</p>
 <div class="days-strip">${w.days.map((r,i)=>`<button class="workday" data-act="workday" data-id="${r.date}" aria-pressed="${selected.date===r.date}" title="${dayText(r.date)} 可用 ${durationText(r.available)}">
 <small>${i?'周'+DAYS[date(r.date).getUTCDay()]:'今天'}</small><strong>${Number(r.date.slice(-2))}</strong>
 <span class="meter"><i style="width:${r.available?100*r.used/r.available:0}%"></i></span><span>${r.used?r.used+' 分':r.available?'空闲':'不排'}</span></button>`).join('')}</div>
 <div class="session-body">${selected.sessions.length?selected.sessions.map(s=>`<button class="session" data-act="openPlan" data-id="${h(s.event)}"><time>${s.start||'灵活'}</time><b>${h(s.name)}</b><span>${durationText(s.minutes)}</span>${I('right',15)}</button>`).join(''):
 `<div class="hint">${selected.available?'当天还有空闲，可以预留给课程或休息。':'这一天没有可用时段，已留空。'}</div>`}</div>
 <small class="week-explanation">按首轮预计投入与剩余任务估算，不改动交件日期。条件待补或规则待核的比赛暂不占用时段。</small>
 </section>`
}
function plansView(){
 const active=board.plans.filter(p=>state.taskMode==='进行中'?!p.inactive:p.inactive)
 return `<div class="toolbar spread">${tabs(pairs(['进行中','已结束与归档']),'planFilter',state.taskMode,'switcher')}${actions(button('calendar','导出日历','download'),button('nav','选择赛事','plus','btn primary','events'))}</div>
 <div id="weekView">${weekView()}</div>
 ${board.conflicts.map(r=>note(`到 ${h(r.date)}，${r.count} 项备赛预计还需 ${r.total} 小时。你有约 ${r.capacity} 小时，建议减少 ${r.short} 小时的工作量。`,'warn')).join('')}
 ${active.length?`<div class="plan-grid">${active.map(p=>{
 const d=eventBy(p.event)||p
 return `<section class="plan-card">
    ${emblem(d)}
    <div class="plan-copy"><h2>${h(p.name)}</h2>
     <p class="muted">${h(p.deadline||'等待当届报名通知')}${p.paused?' · 提醒已暂停':''}</p>
     <div class="next-line">${I(p.changes.length?'alert':'clock',16)}${h(p.changes[0]?.action||p.upcoming?.name||'已完成当前准备')}</div>
    </div>
    <div class="plan-meter"><div class="spread">${tag(p.changes.length?'需核对 '+p.changes.length+' 项':board.outcomes[p.outcome]||p.status,p.changes.length?'caution':'')}<b>${p.done} / ${p.total}</b></div>
      <div class="meter"><i style="width:${p.percent}%"></i></div>
    </div>
    ${button('openPlan',arrow(p.inactive?'查看记录':p.changes.length?'检查变更':'继续备赛'),'','btn',p.event)}</section>`}).join('')}</div>`:`<section class="panel">${empty(state.taskMode==='进行中'?'还没有在准备的比赛':'暂无历史记录','加入备赛后，可以安排任务，查看规则变更影响。',nav('events','去选比赛','btn primary'),'flag')}</section>`}
 ${board.feedback.length?`<section class="panel later">${section('实战记录')}${board.feedback.map(r=>`<div class="simple-row"><span>${h(labelBy(r.event))}<small>${h(r.notes||'')}</small></span>${tag(board.outcomes[r.outcome])}<small>${stamp(r.at)}</small></div>`).join('')}</section>`:''}`
}
function projectsList(){
 const list=board.projects.filter(x=>(state.projectType==='全部'||x.kind===state.projectType)&&clean(x.name+x.tags+x.summary).includes(clean(state.projectQuery)))
 return list.length?`<div class="project-list">${list.slice(0,state.projectLimit).map(x=>{
  const tags=x.tags.split(/[,，、\s]/).filter(Boolean).slice(0,4)
  return `<article class="project-card">
    ${emblem(x)}
    <div class="project-copy">
     <h2><button data-act="reuse" data-id="${h(x.id)}">${h(x.name)}</button></h2>
     <small>${h([board.kinds[x.kind],board.rights[x.rights],tags.join(' / ')].filter(Boolean).join(' · '))}</small>
     <p>${h(x.summary)}</p>
    </div>
    <div class="project-tools">${button('reuse',arrow('找比赛'),'','link',x.id)}
      ${actions(iconBtn('editProject','编辑项目','edit',x.id),iconBtn('deleteProject','删除项目','trash',x.id))}
    </div>
   </article>`
 }).join('')}</div>${list.length>state.projectLimit?button('moreProjects','继续查看 · 还有 '+(list.length-state.projectLimit)+' 项','down','btn wide later'):''}`:
  `<div class="panel">${empty('没有对应的项目','可添加课程作业、摄影作品、软件或研究报告。',button('editProject','新建项目','plus','btn primary'),'folder')}</div>`
}
function suggestionsPanel(){
 const idx=board.index
 if(!idx?.linked)return ''
 const caption=idx.auto?idx.count?'有 '+idx.count+' 个项目尚未入库':idx.at?'暂时没有新的作品建议':'正在等待本机空闲':'已暂停查找项目'
 return `<section class="suggestions"><div class="suggest-head">${tile('folder',18)}
 <div><b>${caption}</b><small>只读已关联的项目索引，候选由你选择后加入。${idx.auto&&idx.at?'上次更新 '+h(stamp(idx.at)):''}</small></div></div>
 <div class="actions">${idx.count?button('showTips','选择项目','plus','btn light'):''}${button('toggleIndex',idx.auto?'暂停查找':'恢复查找','','link quiet')}</div></section>`
}
function myPages(key=''){
 const choices=album().pages||[]
 const photos=choices.includes('photos')?button('openPage','我的选片桌','picture','link','photos'):''
 const notes=choices.includes('report')?button('openPage','本机参赛报告','file','link','report'):''
 if(key==='photos')return photos
 return (notes||photos)?actions(photos,notes):''
}
function projectsView(){
 return `<div class="toolbar">${searchField('projectQuery','项目名称、标签或简介',state.projectQuery)}
 <select id="projectType" aria-label="项目类型">${opt({'全部':'全部类型',...board.kinds},state.projectType)}</select>
 ${button('importProject','导入项目','download')+button('editProject','新建项目','plus','btn primary')}</div>
 <p class="private-caption">${I('lock',15)}${board.projects.length} 个项目，本机匹配。项目摘要不发送给模型。</p>${myPages()}${suggestionsPanel()}<div id="projectsList">${projectsList()}</div>`
}



function currentHash(){return location.hash.slice(1).split('/')[0]}
async function go(page,restore=false){
 if(!Object.hasOwn(routes,page))page='today'
 const seq=++renderId
 if(state.page!==page){
  state.scroll[state.page]=window.scrollY
  for(const id of ['confirm','modal','sheet'])if(el(id).open)close(id)
 }
 state.page=page
 shell()
 if(['settings','sources','inbox'].includes(page))el('content').innerHTML=skeleton()
 if(page==='settings')settings=await request('settings')
 if(page==='sources')[registry,{items:articles}]=await Promise.all([request('sources'),request('articles')])
 if(page==='inbox')inbox=await request('inbox')
 if(seq!==renderId)return
 const render={today:todayView,events:eventsView,plans:plansView,projects:projectsView,settings:()=>settingsView(),sources:()=>sourcesView(),inbox:()=>inboxView()}[page]
 const scroll=restore?window.scrollY:(state.scroll[page]||0)
 el('content').innerHTML=render()
 updateLive()
 window.scrollTo(0,scroll)
}
function navigate(page){
 if(el('modal').open)close()
 if(el('sheet').open)close('sheet')
 if(currentHash()!==page)location.hash=page
 else go(page,true).catch(fail)
}
async function refresh(show=true){
 ;[board,status]=await Promise.all([request('board'),request('status')])
 if(show)await go(state.page,true)
 else updateLive()
}
async function tick(force=false){
 if(refreshing||document.hidden&&!force)return
 refreshing=true
 try{
  const s=await request('status')
  const old=status
  status=s
  if(el('sheet').open&&detail&&s.rev!==detail.revision&&!$('#sheet [data-act="reloadEvent"]')){
   const bar=$('#sheet .detail-top')
   if(bar)bar.insertAdjacentHTML('beforeend',button('reloadEvent','后台资料已更新，刷新参赛判断','refresh','btn light live-reload'))
  }
  if(board.revision!==s.rev||Math.floor(s.now/60)!==Math.floor((board.now||0)/60)){
   if(!topDialog()&&!document.activeElement?.matches('input,textarea,select')&&['today','plans','projects','events'].includes(state.page)){
    const b=await request('board')
    const delta=b.revision!==board.revision||dayString(date(b.now))!==dayString(date(board.now))||b.stats.verified!==board.stats.verified
    board=b
    if(delta)await go(state.page,true)
   }
  }
  if((s.last!==registry.state?.last||s.rev!==registry.state?.rev)&&state.page==='sources'&&!topDialog()&&!document.activeElement?.matches('input,textarea,select')){
   ;[registry,{items:articles}]=await Promise.all([request('sources'),request('articles')]);el('content').innerHTML=sourcesView()
  }
  if(s.unread!==old.unread&&state.page==='inbox'&&!topDialog()){inbox=await request('inbox');el('content').innerHTML=inboxView()}
  updateLive()
 }catch(e){
  $$('[data-live]').forEach(x=>x.textContent='服务已断开')
  if(force&&!state.quitting)tell(e.message,'error')
 }finally{refreshing=false}
}
function fail(e){tell(e?.message||'没有完成，请重新尝试','error',5000)}
async function init(){
 try{
  await Promise.all([refresh(false),installAlbum(request)])
  await go(currentHash()||'today')
  window.addEventListener('hashchange',()=>go(currentHash()).catch(fail))
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)tick(true)})
  setInterval(()=>tick(),15000)
 }catch(e){
  el('content').innerHTML=empty('无法打开本机助手',e.message,button('reload','重新加载','refresh'))
 }
}
function commandView(word=''){
 const q=clean(word),events=board.events.filter(d=>matching(d,q)).slice(0,q?12:5)
 const projects=board.projects.filter(p=>q&&clean(p.name+p.summary+p.tags).includes(q)).slice(0,6)
 return `<div class="search-mini"><h4>${q?'比赛':'相关比赛'}</h4>
 ${events.map(d=>`<button data-act="event" data-id="${h(d.key)}">${emblem(d,18)}<span><b>${h(d.short)}</b><small>${h(displayTime(d)||d.category)}</small></span>${tag(d.label,color(d))}</button>`).join('')}
 ${projects.length?`<h4>我的项目</h4>${projects.map(p=>`<button data-act="reuse" data-id="${h(p.id)}">${emblem(p,18)}<b>${h(p.name)}</b>${I('right',16)}</button>`).join('')}`:''}
 ${!events.length&&!projects.length?empty('本机暂未收录','可以添加主办方网站，或导入通知原文。',button('newsource','添加官方来源','plus','btn primary')):''}</div>`
}
function search(){
 if(el('confirm').open)return
 pop('modal',`<div class="spot-head">${I('search',22)}<input id="spot" placeholder="搜索比赛、简称或历史项目" type="search" aria-label="搜索比赛或项目" autofocus><kbd>Esc</kbd></div><div id="spotBody">${commandView()}</div>`,'spot')
}
async function quick(a,id,node){
 switch(a){
 case 'nav':navigate(id);break
 case 'close':close(id||'modal');break
 case 'reload':location.reload();break
 case 'search':search();break
 case 'more':modal('更多',`<div class="menu-list">${['inbox','sources','settings'].map(k=>button('nav',routes[k][0]+I('right'),routes[k][1],'menu-row',k)).join('')}</div>`);break
 case 'skin':{
    const fromTop=!!node.closest('#top')
    await chooseSkin(id)
    $(fromTop?'#top [data-act=skin]':'[data-act=skin][data-id="'+id+'"][aria-pressed]')?.focus({preventScroll:true})
    break
  }
 case 'choosePoster':editPoster(id);break
 case 'openPage':await request('open-page',{id});break
 case 'removePoster':{
   if(await confirmChoice('移除这张封面？','只移除本机预览，原图会保留。','移除',true)){
    await updateAlbum({op:'remove',event:id});syncAppearance()
   }
   break
 }
 case 'workFor':await showEvent(id,'works');break
 case 'event':case 'openPlan':
  if(el('modal').open)close()
  await showEvent(id,a==='event'?'verdict':'plan');break
 case 'homefilter':state.homePick=id;el('homeList').innerHTML=homeList();break
 case 'filter':state.filter=id;state.max=27;el('eventResults').innerHTML=eventResults();break
 case 'moreEvents':state.max+=36;el('eventResults').innerHTML=eventResults();break
 case 'resetEvents':Object.assign(state,{filter:'全部',scope:'全部',query:'',max:27});el('content').innerHTML=eventsView();break
 case 'planFilter':state.taskMode=id;el('content').innerHTML=plansView();break
 case 'month':{
   const [y,m]=(state.month||today().slice(0,7)).split('-').map(Number)
   state.month=id==='0'?today().slice(0,7):dayString(new Date(Date.UTC(y,m-1+Number(id),1))).slice(0,7)
   state.day='';state.allDates=false;el('calendar').innerHTML=calendar();break
 }
 case 'workday':state.workday=id;el('weekView').innerHTML=weekView();break
 case 'jumpDate':{
    state.allDates=true;state.day=id;state.month=id.slice(0,7)
    el('calendar').innerHTML=calendar()
    const cell=$('.cal-grid button.selected')
    if(cell){cell.focus({preventScroll:true});$('#calendar .date-head').scrollIntoView({block:'nearest',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})}
    break
  }
  case 'showDates':state.allDates=!state.allDates;el('calendar').innerHTML=calendar();break
 case 'day':state.allDates=false;state.day=id===state.day?'':id;if(state.day)state.month=state.day.slice(0,7);el('calendar').innerHTML=calendar();break
 case 'settings':state.setting=id||'profile';navigate('settings');break
 case 'calendar':await download('calendar'+(id?'?id='+encodeURIComponent(id):''),'开赛路-备赛日历.ics');break
 case 'start':{
    const previous=board.plans.find(x=>x.event===id)
    if(previous?.inactive){await showEvent(id,'plan');return}
    await request('plan',{op:'start',event:id})
    await refresh()
    await showEvent(id,'plan')
    tell('已加入备赛，当前规则已保存')
    break
 }
 default:await extra(a,id,node)
 }
}
document.addEventListener('click',async(e)=>{
 if(e.target instanceof HTMLDialogElement){
  const box=e.target.getBoundingClientRect()
  if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)close(e.target.id)
 }
 const node=e.target.closest('[data-act]')
 if(!node||node.disabled||node.dataset.busy)return
 e.preventDefault()
 node.dataset.busy='1'
 try{await quick(node.dataset.act,node.dataset.id??'',node)}
 catch(err){fail(err)}
 finally{delete node.dataset.busy}
})
for(const id of ['modal','sheet','confirm']){
 const e=el(id);e.addEventListener('cancel',ev=>{ev.preventDefault();close(id)})
 e.addEventListener('close',()=>{document.body.classList.toggle('locked',!!topDialog());syncSnack()})
}
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();search()}
 if(el('spot')&&el('modal').open&&['ArrowDown','ArrowUp','Enter'].includes(e.key)){
  const rr=$$('#spotBody button')
  if(!rr.length)return
  const focused=rr.indexOf(document.activeElement)
  if(e.key==='Enter'){if(document.activeElement===el('spot')){e.preventDefault();rr[0].click()}return}
  e.preventDefault();rr[e.key==='ArrowDown'?(focused+1)%rr.length:focused<1?rr.length-1:focused-1].focus()
 }
})
document.addEventListener('input',e=>{
 const i=e.target
 if(i.id==='eventQuery'){state.query=i.value;state.filter=i.value?'全部':'建议关注';state.max=27;el('eventResults').innerHTML=eventResults()}
 if(i.id==='projectQuery'){state.projectLimit=30;state.projectQuery=i.value;el('projectsList').innerHTML=projectsList()}
 if(i.id==='spot')el('spotBody').innerHTML=commandView(i.value)
 if(i.id==='sourceQuery'){state.sourceQuery=i.value;state.sourcePage=30;el('sourceList').innerHTML=sourceList()}
 if(i.id==='importQuery')renderMatches(i.value)
})
document.addEventListener('change',async(e)=>{
 const i=e.target
 try{
 if(i.dataset.change==='pictures'){
   try{await chooseSkin(album().skin,i.checked)}catch(e){i.checked=!i.checked;throw e}
   return
 }
 if(i.dataset.change==='poster'){
   const form=i.form,file=i.files[0],frame=el('newPoster')
   frame.replaceChildren();frame.hidden=true;form.preview=null
   if(!file)return
   const result=await preparePhoto(file)
   if(!i.isConnected||file!==i.files[0])return
   form.preview=result
   const photo=new Image();photo.alt='封面预览';photo.src='data:image/jpeg;base64,'+result.plate
   frame.append(photo);frame.hidden=false
   return
 }
 if(i.id==='extraFilter'){state.filter=i.value||'建议关注';state.max=27;el('eventResults').innerHTML=eventResults();el('extraFilter').focus({preventScroll:true})}
 if(['order','scope'].includes(i.id)){state[i.id]=i.value;state.max=27;el('eventResults').innerHTML=eventResults()}
 if(i.id==='projectType'){state.projectLimit=30;state.projectType=i.value;el('projectsList').innerHTML=projectsList()}
 if(i.id==='sourceKind'){state.sourceKind=i.value;state.sourcePage=30;el('sourceList').innerHTML=sourceList();el('coverage').innerHTML=coverageView(registry.coverage)}
 if(i.id==='noticeType'){state.noticeType=i.value;state.sourcePage=30;el('sourceList').innerHTML=sourceList()}
 if(i.matches('[data-change]'))await onChange(i)
 }catch(e){fail(e)}
})
document.addEventListener('submit',async e=>{
 const f=e.target
 if(f.method==='dialog')return
 e.preventDefault()
 if(!f.dataset.form||f.dataset.busy)return
 const submit=e.submitter
 f.dataset.busy='1'
 const content=submit?.innerHTML
 let timer
 if(submit){
   submit.disabled=true
   submit.setAttribute('aria-busy','true')
   timer=setTimeout(()=>{if(submit.isConnected)submit.textContent='处理中…'},230)
 }
 try{await submitForm(f,pageData(f),submit?.value)}
 catch(err){fail(err)}
 finally{
  clearTimeout(timer);delete f.dataset.busy
  if(submit){submit.disabled=false;submit.removeAttribute('aria-busy');if(submit.innerHTML!==content)submit.innerHTML=content}
 }
})
init()



const field=(label,inner,help='',cls='')=>`<label class="field ${cls}"><span>${h(label)}</span>${inner}${help?`<small>${h(help)}</small>`:''}</label>`
const textInput=(name,value='',placeholder='',attr='')=>`<input name="${name}" placeholder="${h(placeholder)}" value="${h(value)}" ${attr}>`
const select=(name,map,selected,attr='')=>`<select name="${name}" ${attr}>${opt(map,selected)}</select>`
const textarea=(name,value='',placeholder='',attr='')=>`<textarea name="${name}" placeholder="${h(placeholder)}" ${attr}>${h(value)}</textarea>`
const submit=(label='保存',value='save',cls='primary')=>`<button type="submit" value="${value}" class="btn ${cls}">${h(label)}</button>`
const toggle=(name,label,desc,on,attr='')=>`<label class="toggle"><span><b>${h(label)}</b>${desc?`<small>${h(desc)}</small>`:''}</span><input name="${name}" type="checkbox" ${check(on)} ${attr}><i></i></label>`
const rowLink=(title,url,meta='')=>{const a=link(url,title,'source-title');return a?`<div class="source-item">${a}<small>${h(meta||domain(url))}</small></div>`:''}
const changeNames={'news':'赛务动态','award':'历届与结果','change':'变更通知','call':'报名线索','rule':'规则材料'}
const whichTab={verdict:'参赛判断',plan:'备赛清单',works:'作品与评分',evidence:'通知与依据',ask:'备赛问答'}
async function showEvent(key,tab='verdict',restore=false){
 const seq=++viewSeq
 const top=restore?el('sheet').scrollTop:0
 if(state.key!==key)state.question=''
 state.key=key;state.tab=tab
 if(!restore&&!el('sheet').open)pop('sheet',skeleton())
 try{
  const data=await request('event?id='+encodeURIComponent(key))
  if(seq!==viewSeq)return
  detail=data;renderEvent(top)
 }catch(e){if(seq===viewSeq){close('sheet');throw e}}
}
function renderEvent(top=0){
 const {decision:d,plan:v}=detail
 const body={verdict:verdictTab,plan:planTab,works:worksTab,evidence:evidenceTab,ask:askTab}[state.tab]()
 const btn=v.plan?button('tab',v.inactive?'查看记录':'查看备赛','flag','btn light','plan'):button('start','加入备赛','plus','btn primary',d.key)
 pop('sheet',`<header class="detail-top">
   <div class="title-bar"><div>${emblem(d)}<div><h2>${h(d.short)}</h2><small>${h([d.feed,d.edition||d.category].filter(Boolean).join(' · '))}</small></div></div>
    <div class="actions">${iconBtn('choosePoster','设置比赛封面','picture',d.key)}${state.tab!=='plan'?btn:''}${iconBtn('close','关闭详情','x','sheet')}</div></div>
    ${tabs(whichTab,'tab',state.tab)}</header>
  <section class="detail-body">${body}</section>`)
 el('sheet').scrollTop=top
 if(state.tab==='ask'&&state.question)answerLocal(state.question)
}
function verdictTab(){
 const {decision:d,plan:v,answers:a}=detail
 const pending=detail.articles.filter(x=>d.pending.includes(x.id))
 const answer=d.check||{}
 const budget=d.work.capacity
 const deadlineTitle=['review','changed'].includes(d.state)?'上次记录 · 待核':d.personal_due?'本人核对的截止':d.route==='campus_check'?'全国上限 · 校内另核':'截止'
 const format=d.rule.team?['组队',d.rule.team[1]===1?'个人':d.rule.team.join(' – ')+' 人']:
   d.tags?.includes('摄影')?['提交形式',d.route==='email'?'邮件投稿':d.route==='show'?'摄影展征稿':'摄影作品']:['组队','需查本届通知']
 const common=[[deadlineTitle,displayTime(d)||'未核到本届截止日'],format,['首轮投入',d.rule.hours?'约 '+d.work.need+' 小时':'待评估']]
 const when=d.personal_due?'本人核对 · 北京时间':d.checked_at?'上次核验 '+stamp(d.checked_at,false):'未确认本届入口'
 return `<div class="answer-card ${color(d)}">
 <div class="spread">${tag(d.label,color(d))}<small>${h(when)}</small></div>
 <h2>${h(a.eligibility)}</h2>${d.state==='conditional'&&d.conditions?'':`<p>${h(a.why)}</p>`}
 ${d.conditions?`<p class="conditions">${h(d.conditions)}</p>`:''}
 <div class="facts">${common.map(([label,value])=>`<div><small>${h(label)}</small><b>${h(value)}</b></div>`).join('')}</div>
 ${actions(d.official?link(d.official,d.route==='email'?'查看投稿原文':d.route==='organizer'?'查看主办方说明':'前往官方入口','btn primary'):'',d.state==='missing'&&!d.check?.rows?.length?button('profileQuick','补充参赛资料','user','btn primary'):'',button('tab','核对通知原文','file','btn','evidence'))}</div>
 ${d.sessions?.length?`<div class="block">${section('选择备赛场次')}
 <p class="muted">这里只调整本机计划。缴费和换场请到官网办理，均须在开赛前一小时完成。已选场次不会自动顺延。</p>
 ${d.sessions.map((s,i)=>`<div class="simple-row"><span>${h(s.track)}<small>${h(s.day)}　13:00 缴费截止 · 14:00–17:00 比赛</small></span>${s.track===d.track?tag(s.closed?'已选 · 已截止':'当前计划',s.closed?'':'ready'):s.closed?tag('已截止'):button('chooseSitting','选这场','','btn',s.track)}</div>`).join('')}</div>`:''}
 ${pending.length?`<div class="block">${section('待核对的通知')}${pending.map(articleLine).join('')}</div>`:''}
 ${v.changes.length?note(`${h(a.change)} ${button('tab','检查影响','','link','plan')}`,'warn'):''}
 ${d.fee?`<p class="rule-limit">${I('file',17)}${h(d.fee)}</p>`:''}
 ${d.rule.limits&&d.rule.limits!==d.conditions?`<p class="rule-limit">${I('shield',17)}${h(d.rule.limits)}</p>`:''}
 ${answer.rows?`<section class="block">${section('我的条件',tag(answer.complete?'已确认':d.unchecked?'还剩 '+d.unchecked+' 项':'请核对',answer.complete?'ready':'caution'),'规则或学籍变化后，需要重新确认。')}
  ${answer.expired?note('此前答案依据的条件已变化，本次请重新选择。','warn'):''}
  <form data-form="check">${answer.rows.map((q,i)=>`<div class="verify-row"><div><b>${h(q.text)}</b>${q.value==='no'?`<p class="bad">${h(q.help)}</p>`:''}</div>
    <div class="radio-choice">${ids({yes:'符合',no:'不符',unknown:'待确认'}).map(([code,label])=>`<label><input type="radio" name="${h(q.key)}" value="${code}" ${check(code===q.value)}><span>${label}</span></label>`).join('')}</div></div>`).join('')}
   <div class="actions end">${submit('更新资格判断')}</div></form></section>`:''}
 <div class="block">${section('准备什么',button('tab','打开清单 '+I('right',14),'','link','plan'))}
  ${d.materials.length?`<ol class="steps">${d.materials.map(m=>`<li>${h(m)}</li>`).join('')}</ol>`:`<p class="muted">${h(a.next)}</p>`}
 </div>
 <div class="block">${section('可以参考的作品',button('tab','作品与评分 '+I('right',14),'','link','works'))}<p class="body-copy">${h(a.reuse)}</p>
 ${d.rule.reuse?`<p class="muted later-sm">${h(d.rule.reuse)}</p>`:''}</div>
 <div class="block">${section('赛程与报名节点','','精确时刻统一换算为北京时间。未公布时刻的日期按主办方原文保留。')}
  ${stageList(d)}</div>
 <div class="block">${section('与你的匹配依据',button('profileQuick','修改资料','user','link'))}
  <div class="chips wrap">${d.reasons.map(t=>tag(t)).join('')}</div>
  ${budget!=null?note('按首轮估算需 '+d.work.need+' 小时，截止前约可安排 '+budget+' 小时。'+(budget<d.work.need?'建议缩小首版范围，或尽早找队友分工。':'时间估算已扣除你填写的忙碌期。'),budget<d.work.need?'warn':'ok'):''}</div>`
}
function stageList(d){
 return d.stages.length?`<div class="timeline">${d.stages.map(([a,b],i)=>`<div class="stage"><span>${h(a)}</span><b>${h(b)}</b>${d.campus&&!i?tag('优先','caution'):''}</div>`).join('')}</div>`:
  `<p class="muted">未发现可确认的当届节点。可在备赛清单中添加个人日程。</p>`
}
function changesView(v){
 if(!v.changes.length)return ''
 return `<div class="diff-panel">${section('这次需要调整什么',tag(v.changes.length+' 处变化','caution'))}
 ${v.changes.map(c=>`<details class="diff" open><summary>${h(c.label)}</summary><div class="before-after"><div><small>原记录</small><p>${h(c.before)}</p></div><div><small>当前记录</small><p>${h(c.after)}</p></div></div>
 <p>${h(c.action)}</p>${c.affected?.length?`<div class="chips wrap">${c.affected.map(t=>tag(t,'caution')).join('')}</div>`:''}</details>`).join('')}
 ${v.can_accept?actions(button('accept','采用新版并重排日期','check','btn primary'),button('accept','重排并重开受影响任务','','btn','reopen')):
 note('核对未完成，原进度仍保留。'+button('tab','查看变更依据','','link','evidence'),'warn')}</div>`
}
function taskRow(t,v){
 const name=`<b>${h(t.name)}</b>`
 const status=t.stale?'已失效':t.conflict?'晚于报名截止':t.review?'需复核':t.done?'已完成':t.days<0&&t.days!==null?'逾期':t.days===0?'今天':t.phase?(t.group||'赛程'):''
 const when=t.date?dayText(t.date)+(t.clock?' '+t.clock:''):'未定'
 return `<div class="task-row ${t.done?'done':''}">${v.plan?`<button type="button" class="checkmark" role="checkbox" data-act="toggleTask" data-id="${h(t.key)}" aria-label="${h(t.name)}" aria-checked="${t.done}">${I('ok',15)}</button>`:''}
  <div><div class="task-head">${name}${status?tag(status,t.done?'ready':t.review||t.days<0?'caution':'neutral'):''}</div><p>${h(t.detail)}</p>
  ${t.proposed&&t.date!==t.proposed?`<small class="proposed">新安排 · ${h(t.proposed)}</small>`:''}</div>
  <div class="task-tools"><time>${h(when)}</time>${t.key.startsWith('u-')?actions(!t.notice?iconBtn('addTask','编辑任务','edit',t.key):'',iconBtn('removeTask','移除任务','trash',t.key)):''}</div></div>`
}
function planTab(){
 const {decision:d,plan:v}=detail
 const plan=v.plan
 const current=plan?board.outcomes[plan.outcome]:'计划预览'
 const remain=v.options&&Object.keys(v.options).length
 return `${changesView(v)}
 <div class="plan-head"><div class="spread"><div><small>${h(current)} · ${v.done} / ${v.total} 项完成</small><h2>${h(v.inactive?'已结束或归档':v.upcoming?.name||'当前任务已完成')}</h2></div>
 ${plan?`<strong>${v.percent}<small>%</small></strong>`:button('start','加入备赛','plus','btn primary',d.key)}</div>
 <div class="meter"><i style="width:${v.percent}%"></i></div>
 <p class="muted">${h(plan?([v.project,plan.team?plan.team+' 人队':'',plan.paused?'提醒暂停':''].filter(Boolean).join(' · ')||'可添加队友人数、作品和备赛笔记'):'加入后保存这份清单和通知版本。日期是建议排期，可以另外设置比赛节点。')}</p>
 ${plan?actions(button('planEdit','关联作品与队伍','edit'),button('outcome','记录结果','award'),button('calendar','导出日历','download','btn',d.key)):''}
 ${plan?.notes?`<p class="memo">${h(plan.notes)}</p>`:''}</div>
 ${!d.available&&!d.personal_ready?note('目前尚不能确认可报名。可以保留准备任务，报名倒计时与交件导出会等到核实后再启用。','warn'):''}
 <section class="block">${section('准备清单',plan?button('addTask','加待办','plus','link'):'')}
  <div class="task-list">${v.tasks.filter(t=>!t.phase).map(t=>taskRow(t,v)).join('')}</div></section>
 <section class="block">${section('校赛、省赛与后续节点',plan?button('addStage','加节点','plus','link'):'','只有确认适用的晋级阶段才会进入你的日程。')}
  ${stageList(d)}
  ${plan&&remain?`<div class="stage-options">${ids(v.options).map(([k,x])=>button('useStage','加入 '+h(x.name)+' · '+h(x.date),'plus','btn',k)).join('')}</div>`:''}
  ${v.tasks.filter(t=>t.phase).map(t=>taskRow(t,v)).join('')}</section>
 ${plan?`<div class="block">${actions(button('mute',plan.paused?'恢复提醒':'暂停提醒',plan.paused?'play':'pause'),button('archive',plan.archived?'恢复计划':'归档计划','box'))}</div>`:''}`
}
function practiceTask(key){
 return detail?.plan?.tasks?.find(t=>t.practice===key)
}
function practiceLink(key){
 const v=detail?.plan
 if(!v?.plan||v.inactive||v.plan.outcome!=='active')return ''
 const t=practiceTask(key)
 return button('practice',t?(t.review?'查看需复核的练习':t.done?'已完成这项练习':'已安排 · '+h(dayText(t.date))):'加入准备清单',t?(t.done?'ok':'calendar'):'plus','link practice-link',key)
}
function planPractice(key){
 const old=practiceTask(key)
 if(old)return taskModal(false,old.key)
 const [kind,id,index]=key.split('-')
 let name='',memo=''
 if(kind==='rubric'){
    const r=detail.decision.rule
    const [t,n,q]=r.rubric[+id]
    name='评分自查 · '+t
    memo=q+'\n适用范围 · '+r.rubric_label
 }else if(kind==='case'){
    const [t,award,fact,step]=detail.lessons.cases[+id]
    name='案例练习 · '+t
    memo=step+'\n参考「'+t+'」 '+award+'。'+fact
 }else if(kind==='ai'){
    const r=detail.insights.find(x=>x.id===id)
    if(!r||r.stale)throw Error('原文版本已改变，请重新分析')
    const x=r.items[+index]
    name=x.label+' · '+x.action
    memo=x.action+'\n模型建议，需核对「'+r.title+'」\n引文「'+x.quote+'」'
 }else return
 taskModal(false,null,{name:name.slice(0,70),detail:memo.slice(0,500),practice:key})
}
function practiceStatus(v,rule){
 if(!v.plan||v.inactive||v.plan.outcome!=='active'||!rule.rubric?.length)return ''
 const rows=rule.rubric.map((r,i)=>practiceTask('rubric-'+i))
 const count=rows.filter(t=>t?.done&&!t.review).length
 return '<p class="muted review-count">自查已完成 '+count+' / '+rows.length+' 项，已安排 '+rows.filter(Boolean).length+' 项。完成数只记录练习进度。</p>'
}
function worksTab(){
 const {decision:d,lessons:l,plan:v}=detail
 const rule=d.rule||{}
 return `<section class="block first">${section('已有项目怎么用',nav('projects','管理项目 '+I('right',15)))}
  ${d.tags.includes('摄影')?myPages('photos'):''}
  ${rule.reuse?note(h(rule.reuse),'warn'):''}
  ${d.projects.length?d.projects.map(p=>`<article class="reuse-card"><div class="spread"><h3>${h(p.name)}</h3>${tag(p.mode,p.mode==='仅借鉴'?'caution':'ready')}</div>
   <p>${h(p.next_step||p.summary)}</p><small>${h(p.limit)}</small><div class="spread"><div class="chips wrap">${p.hits.map(t=>tag(t)).join('')}</div>${v.plan?button('bind',v.plan.project===p.id?'已关联':'关联此项目',v.plan.project===p.id?'ok':'link','link',p.id):''}</div></article>`).join(''):
  empty('暂时没有合适的作品','可以补充课程项目摘要、技能标签和权属记录。',button('editProject','新增项目','plus','btn'),'folder')}</section>
 <div class="block">${section('评分标准',rule.rubric?link(rule.rubric_url||rule.url,'查看来源'):'' )}
  ${rule.rubric?`<p class="muted">${h(rule.rubric_label)}</p>${practiceStatus(v,rule)}<div class="rubric">${rule.rubric.map(([t,n,q],i)=>`<div><div class="spread"><b>${h(t)}</b><b>${h(n)} 分</b></div><div class="meter"><i style="width:${Math.min(100,Number(n)||0)}%"></i></div><p>${h(q)}</p>${practiceLink('rubric-'+i)}</div>`).join('')}</div>`:'<p class="muted">尚未核实本届评分权重。可导入主办方细则，提取评分原句和改进建议。</p>'}
 </div>
 <div class="block">${section('历届获奖作品',tag(l.cases.length+' 个具名案例'))}
 ${l.cases.map(([t,award,fact,step,url],i)=>`<article class="case"><small>${h(award)}</small><h3>${h(t)}</h3><p>${h(fact)}</p>${note('可以练习 · '+h(step))}<div class="spread practice-actions">${link(url,'核对获奖出处')}${practiceLink('case-'+i)}</div></article>`).join('')}
 ${l.observations?.map(o=>`<p class="body-copy"><b>${h(o.label)}</b>　${h(o.action)}</p>`).join('')}
 ${!l.cases.length?'<p class="muted">暂时没有可核对的具名作品。仅凭结果名单无法判断作品技术路线或得分。</p>':''}
 ${detail.notices.filter(n=>/获奖|优秀作品|决赛结果|获评/.test(n.title)).slice(0,4).map(n=>rowLink(n.title,n.url,n.published)).join('')}
 ${actions(button('analyzeEvent','分析已有材料','file','btn primary'),button('addNotice','补充细则或作品','upload','btn',d.key))}</div>
 ${detail.trainingWaiting?note('正在等待分析本场公开案例与评分资料。结果会出现在这里。达到当日上限后自动顺延。'):''}
 ${insightList(detail.insights,true)}`
}
function insightList(rows,training=false){
 if(!rows.length)return ''
 return `<div class="block ai-insights">${section('有引文的分析',tag('模型建议','neutral'))}
 ${rows.map((r,i)=>`<details class="insight" ${!i?'open':''}><summary>${h(r.question||r.title)} ${r.stale?tag('旧版原文','caution'):''}</summary>
 <small>${h(r.model)} · ${stamp(r.at)} · ${(r.ms/1000).toFixed(1)} 秒</small>
 ${r.items.map((x,j)=>`<div><p>${tag(x.label,'ready')} ${h(x.action)}</p><blockquote>${h(x.quote)}</blockquote>${training&&!r.stale?practiceLink('ai-'+r.id+'-'+j):''}</div>`).join('')}
 ${r.article?button('article','对照原文','file','link',r.article):''}</details>`).join('')}
 <p class="hint">引文已与输入材料比对。建议仍需自行核实，不能替代主办方确认。</p></div>`
}



function evidenceTab(){
 const {decision:d,notices,lessons,articles:docs}=detail
 const extra=lessons.links||[]
 return `<div class="block first">${section('当前采信的依据',button('addNotice','补充通知','upload','btn',d.key))}
 ${d.source_issue?note(h(d.source_issue),'warn'):''}
 ${d.evidence.length?d.evidence.map((url,i)=>rowLink(i===0?d.title:domain(url).endsWith('wyu.edu.cn')?'五邑大学校内通知':url===d.rule.url?d.rule.label||'当届规程':url.includes('.pdf')?'主办方 PDF 附件':'报名与赛程依据 '+(i+1),url)).join(''):'<p class="muted">暂未采信当届报名入口。历史资料和个人补充内容仅作参考。</p>'}
 ${d.key&&d.source_status?button('refreshOne','后台复核官网','refresh','btn later-sm','check-'+d.key):''}
 </div>
 <div class="block">${section('本机通知与版本',tag(docs.length+' 份'))}
 ${docs.map(articleLine).join('')||'<p class="muted">尚未保存正文。可以导入老师发的选拔通知、修订公告或比赛规程。</p>'}</div>
 ${d.history?.length?`<div class="block">${section('历史复核提示','','这些是过去的复核结论，不能作为当前报名证明。')}${d.history.map(x=>`<div class="source-item"><b>${h(x.name)}</b><p class="muted">${h(x.note)}</p>${link(x.url,'复核出处')}</div>`).join('')}</div>`:''}
 ${d.past?.reason?`<div class="block">${section('上一届记录')}<p>${h(d.past.reason)}</p>${(d.past.sources||[]).map(x=>rowLink(x.title,x.url)).join('')}</div>`:''}
 <div class="block">${section('公开通知与参考资料')}${notices.map(n=>rowLink(n.title,n.url,[n.published,n.source,n.stage].filter(Boolean).join(' · '))).join('')}${extra.map(x=>rowLink(x.label,x.url)).join('')}</div>`
}
const questions=['我现在能参加吗？','需要准备什么？','哪个旧项目能用？','通知变了要改什么？','什么时候截止？']
function askTab(){
 const d=detail.decision
 return `<section class="block first">${section('常见问题','','选择问题查看本机记录，也可以用配置的模型查阅公开材料。')}
 <div class="question-list">${questions.map((x,i)=>button('question',x,'','question',String(i))).join('')}</div>
 <form class="ask-form" data-form="ask">${textarea('question',state.question||'','例如，初赛要交成品吗？', 'maxlength="500" required rows="3"')}
 <div class="actions end">${submit('查本机记录','local')+submit('用模型查材料','model','')}</div></form>
 <p class="hint">模型只接收本次问题与已选公开材料。请勿在问题中填写联系方式、账号或未公开的作品信息。</p>
 <div id="localAnswer"></div></section>${insightList(detail.insights,true)}`
}
function answerLocal(q){
 const {answers:a,decision:d,plan:v}=detail
 const answers=[]
 if(/能|可不可以|资格|为什么|条件|学籍|报名|队友|要求|年级/.test(q))answers.push(['能否参加',a.eligibility+a.why+' '+d.conditions])
 if(/什么时间|落在|何时|截止|时间|校赛|国赛|省赛|期限|多久|哪天|日期|节点/.test(q))answers.push(['时间安排',d.stages.map(x=>x.join(' · ')).join('\n')||'尚未核到本届日期'])
 if(/准备|提交|材料|作品|报名表|计划书|怎么做|成品|交/.test(q))answers.push(['准备清单',d.materials.join('\n')||a.next])
 if(/旧|项目|复用|原作|借鉴|改编|拿去|往年/.test(q))answers.push(['作品参考',a.reuse+' '+(d.rule.reuse||'')])
 if(/变|调整|影响|延期|重排|新通知/.test(q))answers.push(['变动影响',a.change])
 if(/评分|权重|看重|获奖/.test(q))answers.push(['评审依据',d.rule.rubric?.map(r=>r[0]+' '+r[1]+' 分。'+r[2]).join('\n')||'目前没有能核对的评分权重。'])
 if(!answers.length)answers.push(['能否参加',a.eligibility+a.why],['建议先做',a.next])
 el('localAnswer').innerHTML=`<div class="local-result">${answers.map(([title,text])=>`<h3>${h(title)}</h3><p>${h(text)}</p>`).join('')}${button('tab','查看依据','file','link','evidence')}</div>`
}



const settingNames={profile:'参赛档案',look:'外观',ai:'AI 路由',alerts:'推送提醒',performance:'后台与性能',local:'本机数据'}
const taskNames={discovery:'采集筛选',extract:'规则提取',advice:'备赛分析与答疑'}
function profileForm(p,quick=false){
 const hints=['软件','AI','摄影','机器人','数学','建模','调研','视频','创业','设计','数据分析','英文']
 return `<form data-form="profile" class="local-form">
  <div class="fields">
  ${field('就读学校',textInput('school_name',p.school_name,'例如，五邑大学','maxlength="55"'),'内置五邑大学校内通知。其他学校可自行添加公开来源。')}
  ${field('学籍地区',select('school_region',{mainland:'中国内地',hk:'中国香港',mo:'中国澳门',tw:'中国台湾'},p.school_region))}
  ${field('专业或方向',textInput('major',p.major,'例如，计算机科学与技术','maxlength="64"'))}
  ${field('年级',select('grade',{0:'暂未填写',...Object.fromEntries(Array.from({length:8},(_,i)=>[i+1,(i+1)+' 年级']))},p.grade))}
  ${field('学历层次',select('level',{'':'暂未填写','专科':'专科','本科':'本科','研究生':'研究生'},p.level,'data-change="level"'))}
  <div id="degreeField" ${p.level==='研究生'?'':'hidden'}>${field('研究生层次',select('degree',{'':'暂未填写',master:'硕士',doctor:'博士'},p.degree))}</div>
  ${field('技术水平',select('skill',{0:'暂未填写',...board.skill},p.skill))}
  ${field('每周可投入时间',textInput('hours',p.hours||'','','type="number" min="0" max="80" placeholder="小时"'),'单位为小时。多项备赛共享同一份时间。')}
  ${field('忙碌至',textInput('busy_until',p.busy_until,'','type="date"'),'例如期末考试周，计算时会扣除这段时间。')}
  </div>
  <div class="free-days"><h4>每周哪几天方便备赛</h4>
   <div class="radio-choice multi-choice">${['一','二','三','四','五','六','日'].map((n,i)=>`<label><input type="checkbox" name="weekdays" value="${i}" ${check((p.weekdays||[]).includes(i))}><span>周${n}</span></label>`).join('')}</div>
   ${field('通常从几点开始',textInput('study_time',p.study_time||'','','type="time"'),'不选星期就按每天计算，时间留空表示灵活安排。每周时间在可用日之间均分，忙碌日不排期。')}
  </div>
  <div class="interests">${field('感兴趣的方向',textInput('interests',p.interests.join('、'),'用顿号分隔，或从下方选择','maxlength="220"'))}
   <div class="chips wrap">${hints.map(s=>button('interest',s,'',p.interests.includes(s)?'on':'',s)).join('')}</div>
  </div>
  <div class="form-end">${submit(quick?'保存并重新判断':'保存参赛档案')}<small>仅保存在本机</small></div></form>`
}
function routeFields(id,r,defaultRoute){
 const left=id==='main'
 const selected=r||defaultRoute
 const lead=left?'默认路由':taskNames[id]
 const prefix=id+'-'
 return `<fieldset class="route-field" data-route="${id}"><div class="spread"><legend>${h(lead)}</legend>
  ${left?tag('共用设置','ready'):`<label class="use-override"><input type="checkbox" name="${prefix}on" data-change="override" ${check(r)}>单独设置</label>`}</div>
 <div class="route-inputs" ${left||r?'':'hidden'}>${toggle(prefix+'use_gateway','跟随本机 Magpie 端口','只跟随本机监听地址。使用自填路由时关闭此项。',selected.use_gateway,'data-change="gateway"')}
  <div class="fields">
  ${field('接口基础地址',textInput(prefix+'base',selected.base,'https://your-route.example/v1','type="url" autocomplete="off" spellcheck="false" '+(selected.use_gateway?'readonly':'')),'支持本机 HTTP 和公网 HTTPS。','full')}
  ${field('模型或路由组 ID',textInput(prefix+'model',selected.model,'group/kaisailu',`autocomplete="off" spellcheck="false" list="models-${id}"`)+`<datalist id="models-${id}"></datalist>`)}
  ${field('接口协议',select(prefix+'protocol',{auto:'自动兼容',responses:'Responses',chat:'Chat Completions'},selected.protocol))}
  ${field('API 密钥（可留空）',textInput(prefix+'token','',r?.has_token?'已加密保存，留空保留':'Magpie 默认无需填写','type="password" maxlength="2048" autocomplete="new-password"'))}
  <div class="secret-hint">${r?.has_token?`<label class="use-override"><input type="checkbox" name="${prefix}clear">清除已保存的密钥</label>`:'密钥由 Windows 账户加密。变更接口地址后需重新输入。'}</div>
  </div>
  <div class="route-foot">${submit('保存并读取模型','models-'+id,'')}${submit('保存并测试','probe-'+id,'light')}<span id="connection-${id}" class="muted"></span></div>
  <div id="modelslist-${id}" class="model-results"></div>
 </div>
 ${!left?`<small class="inherited" ${r?'hidden':''}>当前沿用默认路由</small>`:''}</fieldset>`
}
function aiForm(){
 const cfg=settings.ai
 return `<form class="local-form" data-form="ai">
 ${note('要在 Magpie 里换模型，使用 <b>group/kaisailu</b>。在 Magpie 的「路由」中打开「开赛路」，调整组成员或顺序。想直连其他服务时，关闭跟随端口并填写兼容地址。','ok')}
 ${toggle('enabled','启用 AI 辅助','关闭后，资格核对、搜索、项目匹配和排期仍可使用。',cfg.enabled)}
 ${toggle('auto','后台分析公开材料','筛选内置公告和规则。加入备赛后，分析本场已有的公开案例与评分依据。模型服务可能联网并消耗额度。',cfg.auto)}
 <div class="limit-row">${field('每日后台分析上限',textInput('daily',cfg.daily,'','type="number" min="0" max="60" required'))}<span class="muted">今天已调用 ${settings.ai_used} 次。手动提问与测试另计。</span></div>
 ${settings.ai_pending?.count?note(`另有 ${settings.ai_pending.count} 项排队，其中 ${settings.ai_pending.advice} 项为作品与评分分析。达到上限后明天继续，最多等七天。关闭后台分析会清空队列。`):''}
 ${routeFields('main',cfg,cfg)}
 <h3 class="subhead">按用途选择模型</h3>
 ${ids(taskNames).map(([key])=>routeFields(key,cfg.routes[key],cfg)).join('')}
 <div class="form-end">${submit('保存所有路由')}${button('magpieDefault','填入本机默认值','refresh','link')}</div>
 </form>
 <div class="block">${section('最近调用',tag('仅记录用量与状态'))}
 ${settings.ai_log.slice(0,8).map(x=>`<div class="simple-row"><span>${h(taskNames[x.task]||'连接测试')}<small>${h(x.model)} · ${h(x.protocol)} · ${x.automatic?'自动':'手动'}</small></span>${tag(x.ok?'已完成':'未完成',x.ok?'ready':'caution')}<small>${(x.ms/1000).toFixed(1)} 秒 · ${stamp(x.at)}</small></div>`).join('')||'<p class="hint">还没有模型调用记录。</p>'}</div>`
}
function alertForm(){
 const p=settings.alerts
 return `<form class="local-form" data-form="alerts">
 ${toggle('desktop','Windows 桌面提醒',status.tray?'关闭工作台窗口后，助手仍在通知区域运行。':'当前未连接通知区域，提醒仍会进入收件箱。',p.desktop)}
 ${toggle('private','隐藏桌面通知内容','只显示待处理数量，适合上课和投屏。',p.private)}
 ${toggle('rules','规则变更','标出受影响的资格、材料、任务和日期。',p.rules)}
 ${toggle('tasks','准备任务','未完成任务在到期前一天、当天和逾期时提醒。',p.tasks)}
 ${toggle('new','关注来源的新公告','备赛中的赛事、相关专业与兴趣、所选校内来源和自选官网。',p.new)}
  ${toggle('opportunities','今日可核对的比赛','每日最多一条。只选已核到当届公开规则、有相关作品、时间够用的比赛。个人资格需自查。',p.opportunities??p.new)}
 <h3 class="subhead">提前几天提醒</h3>
 <div class="radio-choice multi-choice">${[14,7,3,1,0].map(n=>`<label><input type="checkbox" name="days" value="${n}" ${check(p.days.includes(n))}><span>${n?n+' 天前':'截止当天'}</span></label>`).join('')}</div>
 <p class="muted later-sm">未给出具体时刻时，不推断截止时刻。只读到旧通知时暂停原报名倒计时。</p>
 <div class="fields later">
 ${field('免打扰开始',textInput('quiet_start',p.quiet_start,'','type="time" required'))}
 ${field('免打扰结束',textInput('quiet_end',p.quiet_end,'','type="time" required'))}
 ${field('普通任务、公告和推荐最早推送',textInput('digest',p.digest,'','type="time" required'))}
 ${field('每天最多几次桌面提醒',textInput('limit',p.limit,'','type="number" min="1" max="12" required'))}
 </div>
 ${note('以上按北京时间计算。相邻 20 分钟的提醒会合并。Windows 的专注助手或系统设置可能阻止弹出，收件箱会保留记录。')}
 <div class="form-end">${submit('保存提醒设置')}${button('testNotification','测试桌面提醒','bell')}</div></form>`
}
function performanceForm(){
 const m=settings.memory,p=settings.performance
 return `<div class="metrics">${metric('进程内存',m.memory+' MB')+metric('系统 CPU',m.cpu+'%')+metric('今日采集流量',bytes(settings.used))}</div>
 <form data-form="performance" class="local-form">
 ${toggle('auto','自动后台采集','使用公开页面和文件，单任务低优先级运行。关闭自动采集后仍可手动核对。',p.auto)}
 ${toggle('battery','电池供电时暂缓','仅在接通电源后继续例行任务。',p.battery)}
 ${toggle('fullscreen','游戏或演示时让出资源','系统报告全屏游戏或演示时延后采集，正在运行的网络请求会在下一检查点暂停。',p.fullscreen)}
 <div class="fields later">
 ${field('采集速度',select('mode',{light:'节省资源 · 192 KB/s',balanced:'均衡 · 640 KB/s',fast:'较快 · 1.5 MB/s'},p.mode),'每次仅访问一个来源，限速为单次目标值。')}
 ${field('系统 CPU 达到此值时延后',textInput('cpu',p.cpu,'','type="number" min="30" max="95" required'),'系统使用率，范围 30% 到 95%。')}
 ${field('重点入口复核间隔',select('interval',Object.fromEntries([2,4,6,8,12,16].map(v=>[v,v+' 小时'])),p.interval),'普通目录分散到多天。网站拒绝或限流时延后。')}
 ${field('每日采集流量上限（MB）',textInput('max_mb',p.max_mb,'','type="number" min="8" max="1024" required'),'统计采集响应正文，不包含模型与手动打开的网页。')}
 </div>
 <div class="form-end">${submit('保存性能偏好')}${button('pauseNow',status.pause>status.now?'恢复运行':'暂停 1 小时',status.pause>status.now?'play':'pause')}</div>
 </form>`
}
function localPrefs(){
 return `<div class="simple-row"><span>当前版本<small>独立本机服务 · 仅监听 127.0.0.1</small></span>${tag('v'+settings.version,'ready')}</div>
 ${toggle('startup','登录 Windows 后后台启动',settings.startup.elsewhere?'已有另一份副本设置了登录启动。':settings.startup.supported?'只启动托盘和本机服务，不自动打开工作台。':'请在打包的 Windows 版本中设置。',settings.startup.on,'data-change="startup" '+(settings.startup.supported?'':'disabled'))}
 <div class="block">${section('数据与备份',button('backup','立即备份','download'))}
 <p class="muted">数据库、项目和档案保存在下面的本机目录。自动备份最多留 5 份，手动备份单独保留。备份含个人记录，不要公开分享。</p>
 <code class="path">${h(settings.folder)}</code>
 ${settings.backups.map(s=>`<div class="simple-row"><span>${h(s)}</span></div>`).join('')||'<p class="hint">尚未创建备份。</p>'}
 <div class="actions later">${button('exportProjects','导出项目摘要','download')}${button('calendar','导出备赛日历','calendar')}</div></div>
 <div class="block">${section('退出助手')}<p class="muted">关闭窗口只会收起工作台。退出助手会同时停止后台采集与桌面提醒。</p>
 ${button('shutdown','退出本机助手','','btn later-sm')}</div>`
}
function settingsView(){
 const names=settingNames
 const form={profile:()=>profileForm(settings.profile),look:appearanceForm,ai:aiForm,alerts:alertForm,performance:performanceForm,local:localPrefs}[state.setting]
 return `<div class="settings-layout"><nav class="settings-nav">${ids(names).map(([k,label],i)=>button('setTab',label,['user','sun','route','bell','activity','monitor'][i],k===state.setting?'on':'',k)).join('')}</nav>
 <section class="panel settings-content">${section(names[state.setting])}<div id="settingsForm">${form()}</div></section></div>`
}
function routeForm(f,p,id){
 const prefix=id+'-'
 return {base:p[prefix+'base'],model:p[prefix+'model'],token:p[prefix+'token'],clear:!!p[prefix+'clear'],use_gateway:!!p[prefix+'use_gateway'],protocol:p[prefix+'protocol']}
}
async function saveRoutes(f,p,action){
 const routes={}
 for(const k of Object.keys(taskNames))if(p[k+'-on'])routes[k]=routeForm(f,p,k)
 const cfg={...routeForm(f,p,'main'),enabled:!!p.enabled,auto:!!p.auto,daily:+p.daily,routes}
 await request('settings',{name:'ai',value:cfg})
 settings=await request('settings')
 el('settingsForm').innerHTML=aiForm()
 if(action==='save'){tell('路由已保存，下次调用生效');return}
 const [op,id]=action.split('-')
 const task=id==='main'?'default':id
 const target=el('connection-'+id)
 target.textContent=op==='probe'?'正在测试真实请求…':'读取中…'
 const job=await request('ai',{op,task})
 runJob(job.job,r=>{
   if(op==='probe'){
    target.textContent='通过 · '+r.protocol+' · '+(r.ms/1000).toFixed(2)+' 秒'
    tell('已通过 '+r.model+' 完成测试')
   }else{
    const options=r.models.map(x=>`<option value="${h(x)}"></option>`).join('')
    const list=el('models-'+id)
    if(!list){tell('读取到 '+r.models.length+' 个模型或模型组');return}
    list.innerHTML=options
    target.textContent=r.models.length+' 个模型或模型组'
    el('modelslist-'+id).innerHTML=field('从列表选用',select('pick-'+id,{'':'选择模型…',...pairs(r.models)},'',`data-change="pickModel" data-ref="${id}"`),'选择后请保存所有路由。')
   }
 },'连接模型中',err=>{target.textContent=err.message;tell(err.message,'error')})
}



function metric(label,value,foot=''){return `<div class="metric"><small>${h(label)}</small><b>${h(value)}</b>${foot?`<small>${h(foot)}</small>`:''}</div>`}
const types={verify:'报名核验',campus:'校内公开来源',index:'公告目录',article:'单份通知'}
function sourceTone(key){return key==='verified'?'ready':['document','notices'].includes(key)?'neutral':['ready','historic','empty'].includes(key)?'':'caution'}
function srcName(id){return registry.sources.find(x=>x.id===id)?.name||''}
function articleLine(r){
 return `<button class="article-row" data-act="article" data-id="${h(r.id)}">${tile(r.local?'file':r.kind==='award'?'award':'globe',18)}
 <span><b>${h(r.title)}</b><small>${h([r.local?'仅本机':domain(r.url),r.published||'发布日期待核',r.revision>1?'第 '+r.revision+' 版':''].filter(Boolean).join(' · '))}</small></span>
 ${tag(r.reviewed?'本人已读':r.can_read?changeNames[r.kind]||'有正文':'仅标题',r.reviewed?'':r.kind==='change'||r.revision>1?'caution':r.can_read?'ready':'')}${I('right',16)}</button>`
}
function sourceLine(s){
 const may=s.enabled&&s.cool_until<=status.now&&s.last_at<=status.now-60
 const why=s.enabled?may?'立即复核':s.cool_until>status.now?'冷却至 '+stamp(s.cool_until):'刚核对过，请稍后再试':'先启用来源'
 return `<div class="source-row">
 <div class="source-name"><div>${link(s.url,s.name,'inline-link')}</div>
 <small>${h(types[s.kind])} · ${h(domain(s.url))}${s.origin==='user'?' · 自选':''}</small>
 <p>${h(s.detail||'将按优先级分批核对。')}</p>
 </div>
 <div class="source-right">${tag(s.enabled?registry.labels[s.status]||'待复核':'已停用',s.enabled?sourceTone(s.status):'')}
 <small>${s.last_at?ago(s.last_at):'等待首次读取'}</small><small>${s.enabled?(s.next_at>status.now?'下次 '+stamp(s.next_at):'等待调度'):''}</small></div>
 <div class="actions">${iconBtn('refreshOne',why,'refresh',s.id,may?'':'disabled')}${iconBtn('sourceEnabled',s.enabled?'停用来源':'恢复来源',s.enabled?'pause':'play',s.id)}</div></div>`
}
function sourceList(){
 const q=clean(state.sourceQuery)
 let list=[]
 if(state.sourceTab==='monitor'){
  list=registry.sources.filter(s=>clean(s.name+' '+s.url+' '+s.detail).includes(q)&&(
   state.sourceKind==='全部'||s.kind===state.sourceKind||state.sourceKind==='exceptions'&&sourceTone(s.status)==='caution'||
   s.bucket===state.sourceKind||state.sourceKind==='own'&&s.origin==='user'||state.sourceKind==='paused'&&!s.enabled))
 }else if(state.sourceTab==='docs'){
  list=articles.filter(r=>clean(r.title+' '+domain(r.url)).includes(q)&&(state.noticeType==='全部'||r.kind===state.noticeType||state.noticeType==='local'&&r.local||state.noticeType==='content'&&r.can_read))
 }else if(state.sourceTab==='reviews'){
  list=registry.reviews.filter(r=>clean(r.name+' '+r.note+' '+r.category).includes(q))
 }
 let rows=list.slice(0,state.sourcePage).map(r=>state.sourceTab==='monitor'?sourceLine(r):state.sourceTab==='docs'?articleLine(r):
  `<div class="review-row"><div class="spread">${link(r.url,r.name,'inline-link')||h(r.name)}${tag(r.category,'caution')}</div><p>${h(r.note)}</p></div>`).join('')
 return `<p class="subtle">${list.length} 条记录${state.sourceTab==='monitor'&&list.some(r=>!r.enabled)?'，含 '+list.filter(r=>!r.enabled).length+' 条停用来源':''}</p>${rows||empty('没有相符的记录',state.sourceTab==='docs'?'自动采集会分批保存正文，也可以自己导入通知。':'更换关键词或筛选条件试试。')}
 ${state.sourcePage<list.length?button('moreSources','继续查看','down','btn wide later-sm'):''}`
}
function jobBadge(j){
 if(j.outcome)return tag(registry.labels[j.outcome]||'待核对',sourceTone(j.outcome))
 const states={queued:'等待中',running:'进行中',done:'已完成',cancelled:'已取消',failed:'未完成'}
 return tag(states[j.state]||'待核对',j.state==='failed'?'caution':'')
}
function sourcePane(){
 const mode=state.sourceTab
 if(mode==='runs'){
  return `<div class="queue"><h3>过去 24 小时的实际结果</h3>
   <div class="outcomes">${ids(registry.outcomes||{}).sort((a,b)=>b[1]-a[1]).map(([k,n])=>tag((registry.labels[k]||'待复核')+' · '+n,sourceTone(k))).join('')||'<span class="muted">等待首次核对</span>'}</div>
   <p class="hint">任务数量包含重试和正文读取。只有「入口已核」代表核到了当届报名依据，个人资格还需单独判断。</p>
   <h3>最近的后台任务</h3>
   ${registry.queue.slice(0,10).map(j=>`<div class="simple-row"><span>${h(registry.job_labels[j.kind])} ${h(j.kind==='collect'?srcName(j.subject):'')}<small>${h(j.message||stamp(j.created))}</small></span>${jobBadge(j)}${j.state==='queued'?iconBtn('cancelJob','取消任务','x',j.id):''}</div>`).join('')||'<p class="hint">暂无排队任务</p>'}</div>
   <div class="block">${section('采集记录','','每次执行单独记录是否读到正文、发现通知或核实报名入口。')}
   ${registry.runs.map(x=>`<div class="simple-row"><span><b>${h(srcName(x.source))}</b><small>${stamp(x.at)} · ${x.requests} 次请求 · ${bytes(x.bytes)} · ${(x.ms/1000).toFixed(1)} 秒</small><small>${h(x.detail)}</small></span>${tag(registry.labels[x.status]||'未完成',sourceTone(x.status))}</div>`).join('')||'<p class="muted">尚未产生本机记录。</p>'}</div>`
 }
 const opt=mode==='monitor'?`<select id="sourceKind" aria-label="筛选来源">${ids({'全部':'所有来源',verify:'报名核验',content:'有相关内容',no_recent:'往期或无匹配',blocked:'访问或核验受阻',unseen:'尚未检查',campus:'校内公开来源',index:'公告目录',own:'我的来源',exceptions:'需要复核',paused:'已停用'}).map(([k,v])=>`<option value="${k}" ${state.sourceKind===k?'selected':''}>${v}</option>`).join('')}</select>`:
  mode==='docs'?`<select id="noticeType" aria-label="资料类型">${ids({'全部':'全部材料',local:'本机导入',content:'有正文',...changeNames}).map(([k,v])=>`<option value="${k}" ${state.noticeType===k?'selected':''}>${v}</option>`).join('')}</select>`:''
 return `${mode==='reviews'?note('这里保存了 65 条历史复核意见。来源可能已恢复或再次变化，当前判断以最新核验记录为准。'):''}
 <div class="toolbar later">${searchField('sourceQuery',mode==='docs'?'搜公告标题、域名':'搜索网站或复核意见',state.sourceQuery)}${opt}
 ${mode==='docs'?button('addNotice','导入通知','upload'):mode==='monitor'?button('newsource','添加来源','plus'):''}</div>
 <div id="sourceList">${sourceList()}</div>`
}
function coverageView(c){
 const buckets={content:'有相关内容',no_recent:'往期或无匹配',blocked:'访问或核验受阻',unseen:'尚未检查'}
 const totals=ids(buckets).map(([key,name])=>`<button data-act="sourceBucket" data-id="${key}" aria-pressed="${state.sourceTab==='monitor'&&state.sourceKind===key}" title="筛选${name}的来源"><i class="${key}"></i>${name}<b>${c[key]}</b></button>`).join('')
 return `<div class="spread wrap"><strong>已检查 ${c.attempted} / ${c.total} 个启用来源</strong>${c.unseen?button('coverRemaining','补查剩余 '+c.unseen+' 个','scan','link'):''}</div>
  <div class="coverage-bar" aria-hidden="true">${ids(buckets).map(([key])=>c[key]?`<i class="${key}" style="flex:${c[key]}"></i>`:'').join('')}</div>
  <div class="coverage-key" role="group" aria-label="按上次采集结果筛选">${totals}</div>`
}
function sourcesView(){
 const s=registry.stats,halt=status.pause>status.now,c=registry.coverage
 return `<section class="panel run-panel"><div class="spread wrap">
 <div class="live-title"><span class="pulse" data-pulse></span><strong data-activity></strong></div>
 ${actions(iconBtn('syncSources','刷新本页','refresh'),button('pauseNow',halt?'恢复采集':'暂停 1 小时',halt?'play':'pause'),button('refreshOne','复核重点入口','scan','btn primary'))}</div>
 <div id="coverage" class="reach">${coverageView(c)}</div>
 <div class="metrics">${metric('近 24 小时检查',c.recent+' 个来源',s.count+' 条执行记录')}${metric('新增公告与正文',s.added+' 条',s.modified+' 条正文发生变化')}${metric('本机核实规则',c.checked+' 项',board.stats.conditional+' 项还需个人自查')}${metric('今日采集流量',bytes(registry.used),'上限 '+registry.performance.max_mb+' MB')}</div>
 <div class="spread wrap"><small>${h(registry.metrics.offline?'隔离测试 · 自动访问已关闭':'单任务 · 低优先级')} · 内存 ${registry.metrics.memory} MB · 系统负载 ${registry.metrics.cpu}%</small>${button('settings','调整性能','settings','link','performance')}</div></section>
 <section class="panel later source-panel">${tabs({monitor:'来源',docs:'通知与文件',runs:'执行记录',reviews:'历史复核'},'sourceTab',state.sourceTab)}
 ${sourcePane()}</section>`
}
function inboxView(){
 const dates=inbox.items
 const names={rules:'规则待复核',tasks:'备赛任务',deadline:'报名与赛程',news:'新通知',opportunity:'备赛推荐',article:'正文更新',test:'通道测试'}
 return `<div class="toolbar spread"><div><h2>${status.unread?'有 '+status.unread+' 条未读提醒':'没有未读提醒'}</h2><p class="muted">免打扰 ${h(inbox.prefs.quiet_start)} – ${h(inbox.prefs.quiet_end)} · 每日最多 ${inbox.prefs.limit} 次桌面提醒</p></div>
 ${actions(button('allRead','全部已读','check'),button('settings','推送偏好','settings','btn primary','alerts'))}</div>
 <div class="panel inbox-panel">${dates.map(n=>`<div class="notification ${n.seen?'':'unread'}">
  ${tile(n.kind==='rules'?'alert':n.kind==='tasks'?'flag':n.kind==='article'?'file':'bell',20)}
  <div><div class="spread wrap"><small>${h(names[n.kind])} · ${ago(n.created)} · ${n.snooze>status.now?'稍后 '+stamp(n.snooze):n.seen?'已读':n.sent?'已交给系统':'收件箱'}</small>${!n.seen?tag('未读','ready'):''}</div>
    <h3>${h(n.title)}</h3><p>${h(n.detail)}</p>
    <div class="actions">${n.event||n.id.startsWith('new-')||n.id.startsWith('revision-')?button('openAlert','查看相关事项','arrow','link',n.id):''}${!n.seen?button('seen','标为已读','','link quiet',n.id)+button('snooze','一小时后提醒','','link quiet',n.id):''}</div></div></div>`).join('')||
 empty('还没有新的提醒','加入备赛后，报名截止、准备任务和需要重新核对的规则都会出现在这里。',nav('events','查看近期比赛','btn primary'),'bell')}</div>`
}
async function openArticle(id,keep=false){
 entry=await request('article?id='+encodeURIComponent(id))
 const r=entry
 let actionsRow=actions(r.url?link(r.url,'打开出处','btn'):'',!r.can_read?button('readArticle','后台读取正文','download','btn primary',r.id):'',
 r.local?button('newRevision','导入新版','upload','btn',r.id):'',button('followArticle',r.event?'查看关联赛事':'加入赛事库','flag','btn',r.id))
 let body=`<div class="spread wrap">${tag(changeNames[r.kind]||'通知')}${tag(r.local?'本机导入 · 不自动上传':'来源 · '+domain(r.url),'ready')}</div>
 <div class="later-sm">${actionsRow}</div>${r.can_read&&r.kind!=='award'?'<div class="later-sm">'+button('personalRule',r.rules?.stale?'核对新版个人规则':r.rules?.saved?'编辑本人核对的规则':'核对条件与截止日','calendar','btn light',r.id)+'</div>':''}
 ${r.changes.length?`<div class="block">${section('与上一版对比')}${r.changes.map(c=>`<h3>${h(c.key)}</h3><div class="before-after"><div><small>旧版</small><p>${h(c.before.join(' ')||'未提取到对应原句')}</p></div><div><small>新版</small><p>${h(c.after.join(' ')||'需要核对是否删除')}</p></div></div>`).join('')}</div>`:''}
 ${r.can_read?`<div class="block">${section('本机提取的原句',tag('第 '+r.revision+' 版'))}${r.sections.slice(0,10).map(s=>`<p class="quote-line">${tag(s.label)} ${h(s.quote)}</p>`).join('')||'<p class="muted">没有提取到明确条款，可以查看下方正文。</p>'}
 <details class="original"><summary>查看本机保存的正文</summary><pre>${h(r.content)}</pre></details>
 <div class="actions later">${button('analyzeArticle','提取规则','file','btn primary','extract')}${button('analyzeArticle','分析评分与作品','chart','btn','advice')}${!r.reviewed?button('reviewArticle','已阅读并核对','ok','btn',r.id):tag('本人已读','ready')}</div></div>`:
 note('当前只有公告标题或链接。下载正文后才会进行条款分析，标题不能证明可以报名。')}
 ${insightList(r.insights)}`
 modal(r.title,body,r.published||'日期待核','wide-modal')
}
function eventOptions(chosen){
 const values=board.events.slice().sort((a,b)=>Number(b.active_plan)-Number(a.active_plan))
 return select('event',{'':'不关联，作为独立条目',...Object.fromEntries(values.map(d=>[d.key,d.name]))},chosen)
}
function addNotice(id='',old=null){
 const title=old?.title||''
 modal(old?'导入新版通知':'补充比赛通知',`<form data-form="notice" class="local-form">
 <input type="hidden" name="replace" value="${h(old?.id||'')}"><input type="hidden" name="digest" value="${h(old?.digest||'')}">
 ${field('标题',textInput('title',title,'例如，校内选拔赛补充通知','required maxlength="150" autofocus'))}
 ${!old?field('关联赛事',eventOptions(id),'关联已有计划后，新通知会触发变更核对。'):''}
 ${field('选择文件',`<input type="file" name="attachment" accept=".txt,.md,.pdf,.docx">`,'支持 TXT、Markdown、可提取文字的 PDF 或 DOCX，最大 6 MB。')}
 ${field('或粘贴正文',textarea('content','','可粘贴老师在群里发布的校内安排，建议先删除学号和联系方式。','rows="6" maxlength="120000"'))}
 ${note('只在本机解析。文件内容不会自动交给模型，已有资料会保留上一个版本便于对照。')}
 <div class="form-end">${submit(old?'保存新版':'导入并核对')}</div></form>`)
}
function newSource(){
 modal('跟踪公开来源',`<form data-form="source" class="local-form">
 ${field('来源名称',textInput('name','','学院通知或大赛官网','required maxlength="90" autofocus'))}
 ${field('网址',textInput('url','','https://…','type="url" required maxlength="1800"'))}
 ${field('页面类型',select('kind',{article:'单份公告或 PDF，跟踪正文变化',index:'通知目录，查找新公告'},'article'))}
 ${field('关联赛事',eventOptions(''))}${note('只读取公开页面，不使用浏览器登录信息。遇到登录或验证时停止。自选来源不会自动发给模型。')}
 <div class="form-end">${submit('添加并后台核对')}</div></form>`)
}



function projectModal(id){
 const p=board.projects.find(x=>x.id===id)||{}
 modal(id?'编辑项目':'新建项目',`<form data-form="project" class="local-form"><input name="id" type="hidden" value="${h(p.id||'')}">
 ${field('项目名称',textInput('name',p.name,'作品、课程设计或实践项目','required maxlength="72" autofocus'))}
 <div class="fields">${field('作品类型',select('kind',board.kinds,p.kind||'software'))}${field('权属与参赛记录',select('rights',board.rights,p.rights||'unknown'))}</div>
 ${field('内容与可用成果',textarea('summary',p.summary,'完成了什么，有哪些真实的测试数据、样片、用户或代码？','required maxlength="680" rows="4"'))}
 ${field('技能与主题',textInput('tags',p.tags,'例如，摄影、Android、教育','maxlength="160"'))}
 <div class="form-end">${submit('保存到本机')}<small>只用于本机匹配</small></div></form>`)
}
async function reuseModal(id){
 const p=board.projects.find(p=>p.id===id)
 if(!p)return
 const data=await request('matches?id='+encodeURIComponent(p.id))
 modal(p.name,`<p class="body-copy">${h(p.summary)}</p><div class="block">${section('可参考的赛事',tag('匹配 '+data.matches.length+' 项'))}
 ${data.matches.map(x=>{
  const d=eventBy(x.key);if(!d)return ''
  return `<div class="reuse-card"><div class="spread"><h3>${h(d.short)}</h3>${tag(d.label,color(d))}</div>
  <p>${h(x.next_step||('相关能力 · '+x.hits.join('、')))}</p><small>${h(x.limit)}</small>
  <div class="spread">${tag(x.mode,'caution')}${button('event',arrow('看参赛条件'),'','link',d.key)}</div></div>`
 }).join('')||empty('暂未匹配到赛事','尝试补充作品成果、实际场景和技能标签。')}</div>`,
 '只依据作品摘要匹配。旧项目是否允许参赛，仍需逐项核对。','wide-modal')
}
let candidates=[]
async function importModal(){
 const cfg=await request('settings')
 modal('从历史项目挑选',`<form data-form="projectImport" class="local-form">
  ${cfg.linked?button('scanIndex','读取本机项目总库','folder','btn primary'):''}
  ${field('也可从 JSON 导入','<input type="file" name="index" accept=".json" required>','支持项目总库目录或开赛路导出的项目摘要。')}
  ${note('只提取名称、用途与技能标签，过滤明显含敏感词的项目。不会遍历硬盘或上传本机目录。')}
  <div class="form-end">${submit('预览文件')}</div></form>`)
}
function previewProjects(result){
 const known=new Set(board.projects.map(x=>x.name.toLowerCase()))
 candidates=result.items.filter(p=>!known.has(p.name.toLowerCase())).map((p,i)=>({...p,selected:false,index:i}))
 modal('挑选要导入的项目',`${searchField('importQuery','输入项目名或技能方向')}<div id="importList" class="import-list"></div>
  <div class="spread later-sm"><small id="selectedCount">还没有选择项目</small>${button('confirmImport','导入所选项目','download','btn primary')}</div>`,
  '已跳过同名项目。权属和参赛史默认为待核。','wide-modal')
 renderMatches('')
}
function renderMatches(query){
 const q=clean(query)
 el('importList').innerHTML=candidates.filter(p=>clean(p.name+p.tags+p.summary+(p.match||'')).includes(q)).map(p=>`<label class="import-candidate"><input type="checkbox" data-change="selectProject" value="${p.index}" ${check(p.selected)}><span><b>${h(p.name)}</b><small>${h(p.summary)}</small>${p.match?`<span class="suggest-tag">${h(p.match)} · ${h(eventBy(p.event)?.label||'当前报名状态待核')}</span><small>${h(p.how)}</small>`:''}</span></label>`).join('')||empty('没有可导入的新条目','调整关键词或检查原目录。')
}
function editPlan(){
 const p=detail.plan.plan
 modal('队伍与参考项目',`<form data-form="planEdit" class="local-form">
 ${field('学生队员人数',textInput('team',p.team||'','','type="number" min="0" max="100"'),'包含本人，未确定时留空。报名规则会根据人数重新检查。')}
 ${field('关联作品',select('project',{'':'暂不关联',...Object.fromEntries(board.projects.map(x=>[x.id,x.name]))},p.project),'关联用于整理准备方向，不会自动提交作品。')}
 ${field('备赛笔记',textarea('notes',p.notes,'分工、选题思路、指导老师的建议…','rows="5" maxlength="1600"'))}
 <div class="form-end">${submit('保存并重新判断')}</div></form>`)
}
function taskModal(stage,old,initial={}){
 const task=old?detail.plan.tasks.find(t=>t.key===old):initial
 if(old)stage=task.phase
 const groups=detail.plan.steps
 modal(old?'编辑任务':stage?'添加赛程节点':'添加准备任务',`<form data-form="task" class="local-form">
 <input type="hidden" name="task_id" value="${h(old||'')}">
 <input type="hidden" name="practice" value="${h(task.practice||'')}">
 <input type="hidden" name="phase" value="${stage?'yes':'no'}">
 ${stage?field('阶段',select('group',pairs(groups),task.group||'校赛')):''}
 ${field(stage?'节点名称':'要完成的事',textInput('name',task.name,stage?'例如，学院收齐项目书':'例如，约队友进行第一次答辩演练','maxlength="70" required autofocus'))}
 <div class="fields">${field('日期',textInput('date',task.date||today(),'','type="date" required'))}${field('时间（北京）',textInput('clock',task.clock||'','','type="time"'),'未确定可以留空。')}</div>
 ${field('备注',textarea('detail',task.detail||'','','rows="3" maxlength="500"'))}
 <div class="form-end">${submit('保存任务')}</div></form>`)
}
function outcomeModal(){
 modal('记录备赛结果',`<form data-form="outcome" class="local-form">
 ${field('当前进展或结束原因',select('outcome',board.outcomes,detail.plan.outcome))}
 ${field('复盘笔记',textarea('memo','','这次花了多久？哪里卡住了？哪些成果值得保留？','rows="4" maxlength="600"'))}
 ${note('后续推荐会参考这条结果，适度调整相近方向、难度或时间压力的排序。资格规则不变。')}
 <div class="form-end">${submit('保存结果')}</div></form>`)
}
async function planOp(op,values={},msg='已更新备赛',restore=true){
 const key=state.key,p=detail.plan.plan
 const r=await request('plan',{op,event:key,version:p.version,...values})
 if(el('modal').open)close()
 await refresh()
 await showEvent(key,state.tab,restore)
 if(msg)tell(msg)
 return r
}
async function routeAI(task,question='',doc=null){
 const key=doc?.event||state.key,tab=state.tab
 const cfg=(await request('settings')).ai
 if(!cfg.enabled){tell('模型已关闭，可到设置里的 AI 路由启用','error');return}
 const route=cfg.routes[task]||cfg
 let consent=false
 if(doc&&!doc.may_share){
  consent=await confirmChoice('将这篇材料交给模型？','只发送所选通知的必要文字片段。接口为 '+route.base+'，模型为 '+route.model+'。路由可能转发给联网服务，请确认这份材料可分享。','同意本次分析')
  if(!consent)return
 }
 const job=await request('ai',{op:'analyze',event:key,task,question,article:doc?.id||'',consent,digest:doc?.digest,target:consent?{base:route.base,model:route.model,protocol:route.protocol}:undefined})
 const id=doc?.id
 tell('已在后台开始分析，结果会保存在材料旁边')
 const holder=doc?$('.modal-body'):state.tab==='ask'?$('#localAnswer'):$('.detail-body')
 const line=document.createElement('div')
 line.className='note loading-note';line.innerHTML=`<span class="spin"></span><span>正在通过 ${h(route.model)} 核对引文，可继续浏览。</span>`
 holder?.prepend(line)
 runJob(job.job,async r=>{
   if(id&&entry?.id===id&&el('modal').open)await openArticle(id,true)
   else if(!id&&key===state.key&&el('sheet').open&&!el('modal').open){
    await showEvent(key,state.tab,true)
    if(state.tab===tab)$('.ai-insights',el('sheet'))?.scrollIntoView({block:'start'})
   }
   line.remove()
   tell('已校验 '+r.items.length+' 条引文，建议已保存')
 },'分析材料中',e=>{line.textContent=e.message;tell(e.message,'error',6000)})
}
async function handleImport(r){
 close();await refresh()
 if(el('sheet').open&&r.event===state.key)await showEvent(r.event,'evidence')
 await openArticle(r.id)
 tell(r.stage==='changed'?'新版已保存，可对照旧版':'已在本机提取材料')
}
async function queueSource(id){
 const result=await request('source',{op:'refresh',ids:id?[id]:[]})
 tell('已排入 '+result.count+' 项后台核对')
 if(result.job)runJob(result.job,async r=>{
   await refresh()
   if(el('sheet').open&&state.key)await showEvent(state.key,state.tab,true)
   tell(r.detail||'来源核对已完成',r.status==='verified'?'ok':'info',5000)
 },'正在核对来源')
 if(state.page==='sources')await go('sources',true)
}
async function extra(action,id,node){
 switch(action){
 case 'moreProjects':state.projectLimit+=30;el('projectsList').innerHTML=projectsList();break
 case 'documents':state.sourceTab='docs';state.sourceQuery='';state.noticeType='全部';navigate('sources');break
 case 'chooseSitting':{
  const d=detail.decision
  await request('check',{event:state.key,op:'session',edition:d.edition,track:id,previous:d.track,version:detail.plan.plan?.version})
  await refresh();await showEvent(state.key,'verdict')
  tell(detail.plan.plan?'已切换本机场次，请复核自查和计划变化':'已选择备赛场次，官网报名另行办理');break
 }
 case 'reloadEvent':await showEvent(state.key,state.tab,true);break
 case 'tab':if(detail?.revision!==status.rev)await showEvent(state.key,id);else{state.tab=id;renderEvent()}break
 case 'setTab':state.setting=id;el('content').innerHTML=settingsView();break
 case 'profileQuick':modal('完善参赛档案',profileForm(board.profile,true),'保存后会重新核对现有比赛和准备计划。','wide-modal');break
 case 'interest':{
  const i=node.closest('form').elements.namedItem('interests')
  const tags=new Set(i.value.split(/[，,、\s/]+/).filter(Boolean));if(tags.has(id))tags.delete(id);else tags.add(id)
  node.classList.toggle('on',tags.has(id));i.value=[...tags].join('、');break
 }
 case 'question':state.question=questions[Number(id)];$('#sheet textarea').value=state.question;answerLocal(state.question);break
 case 'analyzeEvent':await routeAI('advice');break
 case 'analyzeArticle':await routeAI(id,'',entry);break
 case 'editProject':projectModal(id);break
 case 'deleteProject':{
  if(!await confirmChoice('移除项目摘要？','只移除开赛路中的摘要，硬盘上的项目文件保持原样。','移除',true))return
  await request('project',{op:'delete',id});await refresh();tell('项目摘要已移除');break
 }
 case 'importProject':await importModal();break
 case 'showTips':previewProjects(await request('project-tips'));break
 case 'toggleIndex':{
   const on=!board.index.auto
   await request('project',{op:'watch',enabled:on})
   await refresh();tell(on?'将在本机空闲时查找历史项目':'已停止自动查找并清除候选');break
 }
 case 'scanIndex':{
  const {job}=await request('project',{op:'preview'})
  tell('正在后台读取项目目录');runJob(job,previewProjects,'整理项目中');break
 }
 case 'confirmImport':{
  const items=candidates.filter(p=>p.selected)
  if(!items.length){tell('请至少选择一个项目','error');return}
  const r=await request('project',{op:'import',items});close();await refresh();tell('已导入 '+r.added+' 项，跳过 '+r.skipped+' 项');candidates=[];break
 }
 case 'reuse':await reuseModal(id);break
 case 'planEdit':editPlan();break
 case 'bind':await planOp('update',{project:id,team:detail.plan.plan.team,notes:detail.plan.plan.notes},'已关联参考项目');break
 case 'toggleTask':await planOp('toggle',{key:id,done:node.getAttribute('aria-checked')!=='true'},'');break
 case 'practice':planPractice(id);break
 case 'addTask':case 'addStage':taskModal(action==='addStage',id);break
 case 'removeTask':if(await confirmChoice('移除自定义任务？','该任务会从备赛清单和后续日历导出中移除。','移除',true))await planOp('remove_task',{key:id});break
 case 'useStage':await planOp('task',{notice:id},'已加入个人赛程');break
 case 'mute':await planOp('pause',{paused:!detail.plan.plan.paused});break
 case 'archive':await planOp('archive',{archived:!detail.plan.plan.archived});break
 case 'outcome':outcomeModal();break
 case 'accept':
  if(await confirmChoice('确认更新这份计划？',id==='reopen'?'将按新截止日期排期，并把受影响的自动准备任务恢复为未完成。':'会重排自动任务，已完成状态和自定义日期都保留。','采用新版'))
   await planOp('accept',{signature:detail.plan.signature,reopen:id==='reopen'},'已建立新版备赛计划',false)
  break
 case 'addNotice':addNotice(id);break
 case 'newRevision':addNotice(entry?.event,entry);break
 case 'personalRule':personalRuleForm(entry);break
 case 'cancelRule':await openArticle(id);break
 case 'clearRule':{
  if(!await confirmChoice('停用这份个人规则？','将撤回由它计算的个人日期和条件，需要重新核对原文。','停用',true))break
  const r=await request('article',{op:'personal_rule',id,clear:true,digest:entry.digest})
  close();await refresh();await showEvent(r.event,'verdict');break
 }
 case 'newsource':newSource();break
 case 'article':await openArticle(id);break
 case 'readArticle':{
  const r=await request('source',{op:'read',id});tell('正在后台读取正文')
  runJob(r.job,async()=>{await refresh();if(entry?.id===id)await openArticle(id);tell('已保存公告正文')});break
 }
 case 'reviewArticle':{
  const key=entry.event
  if(!await confirmChoice('确认已核对这版通知？','仅记录本人已读。官方入口仍需独立核验，受影响的备赛任务可在计划中确认。','已核对'))return
  await request('article',{op:'review',id,digest:entry.digest})
  close();await refresh()
  if(key&&eventBy(key))await showEvent(key,board.plans.some(p=>p.event===key)?'plan':'evidence')
  break
 }
 case 'followArticle':{
  const r=await request('article',{op:'follow',id})
  close();await refresh();await showEvent(r.event);break
 }
 case 'sourceBucket':{
   Object.assign(state,{sourceTab:'monitor',sourceQuery:'',sourceKind:id===state.sourceKind?'全部':id,sourcePage:30})
   el('content').innerHTML=sourcesView();updateLive()
   el('sourceKind').focus({preventScroll:true});el('sourceKind').scrollIntoView({block:'nearest'});break
  }
  case 'sourceTab':state.sourceTab=id;state.sourceQuery='';state.sourceKind='全部';state.noticeType='全部';state.sourcePage=30;el('content').innerHTML=sourcesView();updateLive();break
 case 'moreSources':state.sourcePage+=40;el('sourceList').innerHTML=sourceList();break
 case 'syncSources':await refresh();break
 case 'cancelJob':{const r=await request('cancel',{id});await go('sources',true);tell(r.cancelled?'已移出队列':'任务已经开始或结束');break}
 case 'sourceEnabled':{
  const s=registry.sources.find(s=>s.id===id)
  await request('source',{op:'enabled',id,enabled:!s.enabled})
  await go('sources',true);tell(s.enabled?'已停用来源':'已恢复来源');break
 }
 case 'coverRemaining':{
  const r=await request('source',{op:'coverage'})
  await go('sources',true)
  tell(r.count?'已安排 '+r.count+' 个来源，电脑空闲时依次检查':'其余来源已在等待或正在冷却')
  break
 }
 case 'refreshOne':await queueSource(id);break
 case 'pauseNow':{
  const minutes=status.pause>status.now?0:60
  await request('pause',{minutes});await refresh();tell(minutes?'自动采集已暂停一小时':'已恢复后台调度');break
 }
 case 'allRead':case 'seen':case 'snooze':await request('inbox',{op:action==='allRead'?'all':action,id});await refresh();break
 case 'openAlert':{
  const n=inbox.items.find(x=>x.id===id);await request('inbox',{op:'seen',id});await refresh()
  if(id.startsWith('revision-')||id.startsWith('new-'))await openArticle(id.startsWith('revision-')?id.split('-')[1]:id.slice(4))
  else if(n.event)await showEvent(n.event,n.kind==='opportunity'?'verdict':'plan')
  break
 }
 case 'testNotification':
  if(!settings.alerts.desktop||!status.tray){tell('请启用桌面提醒并确认托盘服务已启动','error');break}
  await request('inbox',{op:'test'});tell('已加入本机测试提醒，请检查通知中心');break
 case 'backup':{
  const r=await request('backup',{});tell('正在创建并校验备份')
  runJob(r.job,async result=>{await refresh();tell('备份校验通过 · '+result.file)});break
 }
 case 'exportProjects':await download('project-export','开赛路-项目摘要.json');break
 case 'magpieDefault':{
  const f=node.closest('form');f.elements['main-base'].value=settings.ai.gateway
  f.elements['main-model'].value=settings.ai.default_model
  f.elements['main-protocol'].value='auto'
  f.elements['main-use_gateway'].checked=true
  f.elements['main-base'].readOnly=true
  tell('已填入 Magpie 默认配置，保存后生效');break
 }
 case 'shutdown':
  if(await confirmChoice('退出本机助手？','停止采集和桌面提醒。下次运行开赛路即可恢复。','退出',true)){
   state.quitting=true;await request('quit',{confirm:'exit'})
   document.body.innerHTML=empty('本机助手已退出','下次运行开赛路即可继续备赛。','','check')
  }
  break
 default:throw Error('功能暂不可用，请刷新工作台')
 }
}



async function onChange(i){
 const f=i.closest('form')
 switch(i.dataset.change){
 case 'level':el('degreeField').hidden=i.value!=='研究生';break
 case 'gateway':{
  const input=$('input[name$="-base"]',i.closest('fieldset'))
  input.readOnly=i.checked
  if(i.checked)input.value=settings.ai.gateway
  break
 }
 case 'override':{
  const outer=i.closest('fieldset')
  $('.route-inputs',outer).hidden=!i.checked;$('.inherited',outer).hidden=i.checked
  break
 }
 case 'pickModel':if(i.value)f.elements[i.dataset.ref+'-model'].value=i.value;break
 case 'selectProject':candidates[Number(i.value)].selected=i.checked;el('selectedCount').textContent='已选 '+candidates.filter(x=>x.selected).length+' 项';break
 case 'startup':{
  try{const r=await request('startup',{enabled:i.checked});i.checked=r.on;tell(r.on?'登录后会在后台启动':'已关闭登录启动')}
  catch(err){i.checked=!i.checked;throw err}
  break
 }
 }
}
async function submitForm(f,p,action){
 switch(f.dataset.form){
 case 'poster':{
   if(!f.preview)throw Error('请等待图片预览完成')
   if(album().covers[p.event]&&!(await confirmChoice('更换已有封面？','会替换开赛路里这场比赛的缩略图，原照片不会被改动。','更换')))return
   await updateAlbum({op:'add',event:p.event,caption:p.caption,...f.preview})
   close();syncAppearance();tell(album().show?'已保存本机封面':'已保存，请在外观里打开自选封面')
   break
 }
 case 'profile':{
  p.hours=+p.hours;p.grade=+p.grade;p.skill=+p.skill
  p.weekdays=new FormData(f).getAll('weekdays').map(Number)
  await request('settings',{name:'profile',value:p})
  if(el('modal').open)close()
  await refresh()
  if(state.key)await showEvent(state.key,'verdict')
  tell('已按新资料重新判断');break
 }
 case 'ai':await saveRoutes(f,p,action);break
 case 'performance':case 'alerts':{
   const name=f.dataset.form
   for(const i of $$('input[type=checkbox]',f))if(i.name!=='days')p[i.name]=i.checked
   if(name==='alerts')p.days=new FormData(f).getAll('days').map(Number)
   await request('settings',{name,value:p});await refresh();tell('已保存偏好');break
 }
 case 'check':
  await request('check',{event:state.key,token:detail.decision.check.token,answers:p})
  await refresh();await showEvent(state.key,'verdict');tell('已重新判断参赛条件');break
 case 'project':
  await request('project',{op:'save',item:p});close();await refresh()
  if(state.key)await showEvent(state.key,'works')
  tell('项目已保存');break
 case 'personalRule':{
   const fd=new FormData(f)
   const values={op:'personal_rule',...p,id:entry.id,digest:entry.digest,levels:fd.getAll('levels'),grades:fd.getAll('grades'),
    materials:p.materials.split('\n').map(t=>t.trim()).filter(Boolean),confirmed:!!p.confirmed,primary:!!p.primary,
    minimum:Number(p.minimum),maximum:Number(p.maximum)}
   const r=await request('article',values)
   close();await refresh()
   await showEvent(r.event,board.plans.some(t=>t.event===r.event)?'plan':'verdict')
   tell('个人规则已保存，已重新核对可用时间和条件')
   break
 }
 case 'projectImport':{
  const file=p.index
  if(!file.size||file.size>28000000)throw Error('请选择 28 MB 以内的项目目录 JSON')
  const r=await request('upload?ext=.json',file,'json',true)
  tell('正在后台整理项目清单');runJob(r.job,previewProjects);break
 }
 case 'planEdit':await planOp('update',{...p,team:+p.team},'已更新作品与队伍');break
 case 'outcome':await planOp('outcome',p,'已记录备赛结果并更新推荐');break
 case 'task':await planOp('task',{...p,phase:p.phase==='yes'},'已保存任务');break
 case 'source':{
  const r=await request('source',{op:'add',...p});close()
  state.sourceTab='monitor';state.sourceQuery='';state.sourceKind='own';navigate('sources')
  tell('已添加，公开页面将在后台读取')
  runJob(r.job,async v=>{await refresh();tell(v.detail)});break
 }
 case 'notice':{
  const file=p.attachment;delete p.attachment
  if(file.size){
    if(file.size>6291456)throw Error('文件过大，单份上限 6 MB')
    if(p.content.trim())throw Error('请选择文件或粘贴正文，避免遗漏材料')
    delete p.content
    p.ext='.'+file.name.split('.').pop().toLowerCase()
    if(!['.pdf','.txt','.docx','.md'].includes(p.ext))throw Error('请选择 PDF、DOCX、TXT 或 Markdown')
    const r=await request('upload?'+new URLSearchParams(p),file,'json',true)
    tell('正在本机解析文件')
    runJob(r.job,handleImport)
  }else await handleImport(await request('article',{op:'import',...p}))
  break
 }
 case 'ask':
  state.question=p.question
  answerLocal(p.question)
  if(action==='model')await routeAI('advice',p.question)
  break
 }
}



function personalRuleForm(r){
 const {saved,stale,suggestion,stages}=r.rules
 const v=saved&&!stale?saved:suggestion
 const checks=(key,arr,selected)=>`<div class="radio-choice multi-choice">${arr.map(x=>`<label><input type="checkbox" name="${key}" value="${h(x)}" ${check(selected.includes(x))}><span>${h(x)}</span></label>`).join('')}</div>`
 const tips=suggestion.candidates||[]
 modal('核对本版通知的个人规则',`<form data-form="personalRule" class="local-form">
  ${note(stale?'原文已变化或已更换学校，原个人规则暂停。请按本版原文重新核对。':'下列预填值来自本机提取，可能识别到其他阶段。请逐项对照原文，没有要求的条件留空。','warn')}
  <details class="original" open><summary>${h(r.title)} · 查看原文</summary><pre class="rule-source">${h(r.content)}</pre></details>
  ${tips.length?`<p class="hint">检测到的日期片段</p>${tips.slice(0,4).map(t=>`<p class="quote-line">${h(t.quote)}</p>`).join('')}`:''}
  <div class="fields later">
  ${field('对应阶段',select('stage',pairs(stages),v.stage))}
  ${field('日期（北京）',textInput('day',v.day||'','','type="date"'),'若原文跨时区，核对换算后再填。')}
  ${field('明确截止时刻',textInput('time',v.time||'','','type="time"'),'只有日期请留空，不能自行补为 23 点 59 分。')}
  ${field('适用专业',textInput('majors',Array.isArray(v.majors)?v.majors.join('、'):v.majors,'不限则留空','maxlength="180"'),'多个专业用顿号分开。')}
  ${field('学生队员最少人数',textInput('minimum',v.minimum||'','','type="number" min="1" max="100"'))}
  ${field('学生队员最多人数',textInput('maximum',v.maximum||'','','type="number" min="1" max="100"'))}
  </div>
  <div class="later"><h4>允许学历 · 可多选，不限则不选</h4>${checks('levels',['专科','本科','研究生'],v.levels||[])}</div>
  <div class="later"><h4>允许年级 · 可多选</h4>${checks('grades',[1,2,3,4,5,6,7,8],v.grades||[])}</div>
  <div class="later">${field('要交的材料（每行一项）',textarea('materials',(v.materials||[]).join('\n'),'例如，学院盖章的申报表','rows="3" maxlength="1600"'))}
  ${field('作品与技术标签',textInput('tags',v.tags,'用于匹配本机项目','maxlength="180"'))}
  ${field('其他限制或说明',textarea('memo',v.memo||'','','rows="2" maxlength="650"'))}</div>
  ${toggle('primary','用于本阶段资格核对与排期','开启后，较早的日期优先。关闭后只记录后续赛程。',v.primary!==false)}
  <label class="import-candidate"><input type="checkbox" required name="confirmed"><span>我已核对本版原文，所填范围适用于我所在的学校与组别。</span></label>
  <div class="form-end">${submit('确认并更新计划')}${button('cancelRule','返回通知','','btn',r.id)}${saved?button('clearRule','停用此规则','','link quiet',r.id):''}</div>
 </form>`,'个人记录不会用来确认主办方是否仍开放报名。','wide-modal')
}
