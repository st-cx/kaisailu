// View logic shared by the catalogue, portfolio and weekly planner. No persistence or API calls.
export const deadlineKey=d=>d.display_deadline||d.deadline||''
export const uncertain=d=>['review','changed','watch'].includes(d.state)
export function closing(d){
 const text=deadlineKey(d)
 if(!text)return '日期待核'
 if(uncertain(d))return '旧日期待核'
 if(d.state==='closed')return '已截止'
 if(d.campus)return '校内优先'
 if(d.only)return '时刻待核'
 if(d.days===0)return '今天 '+text.slice(11,16)
 if(d.days===1)return '明天 '+text.slice(11,16)
 if(d.days>1&&d.days<=7)return d.days+' 天后'
 return text.slice(11,16)
}
export const effort=d=>d.work?.need>0?'约 '+d.work.need+' 小时':'待估算'
export function timelineOrder(a,b){
 function value(d){
  if(!d.due||d.days==null||d.days<0||uncertain(d)||d.state==='closed')return Infinity
  return Date.parse(d.due)||Infinity
 }
 const first=value(a),second=value(b)
 return first===second?0:first-second
}
export const decisions={
 '建议关注':['本届通知',d=>['open','conditional','missing','today','upcoming'].includes(d.state)],
 '全部':['全部',()=>true],
 '有机会报名':['可报或待确认',d=>d.available],
 '有项目线索':['关联项目',d=>!!d.reuse_hint?.name&&d.available],
 '需组队':['需组队',d=>d.needs_team&&d.available],
 '征稿与展览':['征稿与展览',d=>['show','call'].includes(d.route)],
 '资格待补':['待补资料',d=>d.state==='missing'],
 '待核实':['通知待核',d=>['review','watch','changed','personal'].includes(d.state)],
 '已截止':['已截止',d=>d.state==='closed'],
 '条件不符':['条件不符',d=>['ineligible','other'].includes(d.state)],
 '有评分依据':['有评分依据',d=>d.has_rubric],
 '有获奖案例':['有获奖案例',d=>d.has_case]
}
export function catalog(events,s,matches){
 const pool=events.filter(d=>(s.scope==='全部'||d.feed===s.scope)&&matches(d,s.query))
 const result=pool.filter(decisions[s.filter]?.[1]||decisions['全部'][1])
 if(s.order==='due')result.sort(timelineOrder)
 if(s.order==='recent')result.sort((a,b)=>(b.published||'').localeCompare(a.published||''))
 if(s.order==='match')result.sort((a,b)=>b.score-a.score)
 const counts=Object.fromEntries(Object.entries(decisions).map(([k,[label,test]])=>[k,label+' '+pool.filter(test).length]))
 return {result,counts,poolSize:pool.length}
}

export function preparePreview(d){
 const r=d.reuse_hint
 if(!d.available)return d.why||d.guide||'先核实当届通知和报名入口。'
 return r?.step||d.guide||d.reasons?.[0]||'查看参赛条件和所需材料。'
}

// Only summarise each event's first match. The full match list belongs to the project detail.
export function portfolioIndex(events){
 const byName=new Map()
 for(const d of events){
   const name=d.reuse_hint?.name
   if(!name||!d.available)continue
   if(!byName.has(name))byName.set(name,[])
   byName.get(name).push(d)
 }
 return byName
}

export function nearestSelection(events){
 const seen=new Set(),pick=[]
 const choices=events.filter(d=>d.available&&!d.active_plan)
 for(const d of choices){
   if(!d.reuse_hint?.name||seen.has(d.reuse_hint.name))continue
   pick.push(d);seen.add(d.reuse_hint.name)
   if(pick.length===3)break
 }
 return [...new Set([...pick,...choices])].slice(0,3)
}

export function sideBySide(details,{h,button,icon,visual}){
 const items=details.map(x=>x.decision)
 const cell=(d,fn)=>`<td><span class="cmp-phone">${h(d.short)}</span>${fn(d)}</td>`
 const topics=['截止','参赛条件','组队与费用','首轮准备','已有项目','需要准备','下一步']
 const line=(idx,fn)=>`<tr id="compare-${idx}" tabindex="-1"><th scope="row">${topics[idx]}</th>${items.map(d=>cell(d,fn)).join('')}</tr>`
 const plain=s=>`<span>${h(s)}</span>`
 const group=d=>{
   const n=d.rule?.team
   return n?.length?(n[1]===1?'个人':n[0]===n[1]?n[0]+' 人':n.join('–')+' 人'):(d.tags?.includes('摄影')?'按作品投稿':'以通知为准')
 }
 const precondition=d=>{
   const missing=d.check?.rows?.filter(row=>row.value!=='yes')||[]
   return `<b>${h(d.label)}</b>${missing.length?`<ul>${missing.map(r=>`<li>${r.value==='no'?'不符合':'待核对'} · ${h(r.text)}</li>`).join('')}</ul>`:`<p>${h(d.conditions||d.why)}</p>`}`
 }
 const subject=d=>{
   const hint=d.reuse_hint
   if(!hint?.name)return plain('未匹配到项目')
   return `<b>${h(hint.name)}</b><p>${h(hint.mode)} · ${h(hint.step||d.rule?.reuse||'先核实作品限制')}</p>`
 }
 return `<div class="compare-read">
   <div class="spread wrap compare-nav">${button('compareReturn','返回列表','left','link')}
    <small>${items.length} 场比赛 · 北京时间</small>
    <select id="compareJump" aria-label="跳到对比项"><option value="">跳到对比项</option>${topics.map((v,i)=>`<option value="${i}">${v}</option>`).join('')}</select></div>
   <table class="compare-grid"><caption>赛事对比<small>${items.length} 场比赛 · 北京时间</small></caption><thead><tr><th scope="col">比赛</th>
   ${items.map(d=>`<th scope="col"><button data-act="event" data-id="${h(d.key)}">${visual(d)}<span>${h(d.short)}${icon('right',15)}</span></button></th>`).join('')}</tr></thead>
   <tbody>
   ${line(0,d=>`<strong>${h(uncertain(d)?'待重新核对':deadlineKey(d).replace(/ *北京时间$/,'')||'未公布')}</strong>${d.campus?'<p>先办校内报名</p>':''}`)}
   ${line(1,precondition)}
   ${line(2,d=>`<b>${h(group(d))}</b><p>${h(d.fee||'费用未核实')}</p>`)}
   ${line(3,d=>`<b>${h(effort(d))}</b>${d.work?.capacity!=null&&d.available?`<p>截止前可安排约 ${h(d.work.capacity)} 小时</p>`:''}`)}
   ${line(4,subject)}
   ${line(5,d=>d.materials?.length?`<ul>${d.materials.map(s=>`<li>${h(s)}</li>`).join('')}</ul>`:plain(d.guide||'先核对通知'))}
   ${line(6,d=>button(d.active_plan?'openPlan':'event',d.active_plan?'查看备赛':'查看参赛条件','','btn',d.key))}
   </tbody></table>
   <p class="hint">每场的可用时间均根据同一份档案估算。加入备赛后，所有任务共用每周的空闲时间。</p>
 </div>`
}

// Resolve by role and stable item id. Never interpolate input, an event name or a route into a CSS selector.
export function focusMarker(root=document){
 const n=document.activeElement
 if(!n||!root.contains(n)||n===document.body)return null
 return {element:n,id:n.id,act:n.dataset.act,key:n.dataset.id,href:n.getAttribute('href'),name:n.getAttribute('name'),
         choice:/^(radio|checkbox)$/.test(n.type)?n.value:null,form:n.form?.dataset.form,
         parent:n.closest('dialog')?.id||'',page:document.getElementById('page')?.dataset.page}
}
export function restoreFocus(mark,root=document){
 if(!mark)return
 const visible=x=>x&&x.isConnected&&!x.disabled&&x.getClientRects().length&&!x.closest('dialog:not([open])')
 let target=mark.element
 if(!visible(target)){
   if(!mark.parent&&document.getElementById('page')?.dataset.page!==mark.page)return
   if(mark.parent)root=document.getElementById(mark.parent)
   if(!root)return
   if(mark.id)target=document.getElementById(mark.id)
   else if(mark.act)target=[...root.querySelectorAll('[data-act]')].find(x=>x.dataset.act===mark.act&&x.dataset.id===mark.key&&visible(x))
   else if(mark.name)target=[...root.querySelectorAll('[name]')].find(x=>x.name===mark.name&&x.form?.dataset.form===mark.form&&(mark.choice===null||x.value===mark.choice)&&visible(x))
   else if(mark.href)target=[...root.querySelectorAll('a[href]')].find(x=>x.getAttribute('href')===mark.href&&visible(x))
 }
 if(visible(target)&&target!==document.activeElement)target.focus({preventScroll:true})
}
