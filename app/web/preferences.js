// Keep only the original, edited form until it is saved or discarded.
// No storage, serialized credentials, history state or background writes.
const forms=new Map()
const fields=(form,selector)=>Array.from(form.querySelectorAll(selector))
const settingsRoot=()=>document.getElementById('settingsForm')
export const hasDraft=key=>forms.has(key)
const draftable=new Set(['profile','performance','ai','alerts'])

function changed(form){
 return Array.from(form.elements).some(el=>{
   if(!el.name||el.name.startsWith('pick-'))return false
   if(el.type==='checkbox'||el.type==='radio')return el.checked!==el.defaultChecked
   if(el instanceof HTMLSelectElement){
     const initial=Array.from(el.options).findIndex(o=>o.defaultSelected)
     return el.selectedIndex!==Math.max(0,initial)
   }
   return 'defaultValue' in el&&el.value!==el.defaultValue
 })
}
function reflectDraft(form){
 for(const nav of fields(document,'.settings-nav [data-act=setTab]')){
   const dirty=forms.has(nav.dataset.id)
   nav.toggleAttribute('data-draft',dirty)
   if(dirty)nav.setAttribute('aria-description','本窗口中有未保存的修改')
   else nav.removeAttribute('aria-description')
 }
 const message=document.getElementById('draftMessage')
 if(!message)return
 const dirty=!!form&&forms.has(form.dataset.form)
 message.hidden=!dirty
 message.textContent=dirty?'有更改，仅在本窗口暂存':''
 if(!form)return
 form.toggleAttribute('data-draft',dirty)
 const reset=form.querySelector('[data-act=discardPrefs]')
 if(reset)reset.hidden=!dirty
}
export function clearDraft(key){
 const form=forms.get(key)
 if(form){
   for(const secret of fields(form,'input[type=password]'))secret.value=''
   forms.delete(key)
 }
 reflectDraft(settingsRoot()?.querySelector('form'))
}
function renderProfile(form){
 const get=name=>form.elements.namedItem(name)
 const days=fields(form,'input[name=weekdays]:checked').length||7
 const hours=Number(get('hours').value)
 const clock=get('study_time').value
 const [h,m]=(clock||'0:0').split(':').map(Number)
 const gap=24*60-h*60-m
 const limit=Math.floor(gap*days/60)
 const over=hours>limit
 const time=form.querySelector('.time-readout')
 const avg=Math.floor(60*hours/days),extra=(hours*60)%days
 const perDay=extra?avg+'–'+(avg+1):avg
 if(time){
   const warning='所选时段每周最多容纳 '+limit+' 小时。可以提前开始、增加空闲日或减少时长。'
   const summary=hours>0?'每周 '+days+' 天，每天约 '+perDay+' 分钟'+(clock?'，从 '+clock+' 开始。':'，时间灵活。'):'填入每周时长后，可以预览每天的时间。'
   time.textContent=over?warning:summary
   time.classList.toggle('problem',over)
   get('hours').setCustomValidity(over?warning:'')
 }
 const tokens=new Set(get('interests').value.split(/[,，、/\s]+/).filter(Boolean))
 for(const b of fields(form,'[data-act=interest]')){
   const pressed=tokens.has(b.dataset.id)
   b.classList.toggle('on',pressed)
   b.setAttribute('aria-pressed',String(pressed))
 }
 get('interests').setCustomValidity(tokens.size>14?'最多保留 14 个方向，请删去不常用的方向。':'')
}
function annotateRoute(form){
 const msg=form.querySelector('.route-readout')
 if(!msg)return
 const get=name=>form.elements.namedItem(name)
 const on=get('enabled').checked
 const gateway=get('main-use_gateway').checked
 const name=get('main-model').value.trim()
 const group=gateway&&name.startsWith('group/')
 const label=!on?'辅助已关闭':!name?'未填写模型':group?'使用 Magpie 路由组':gateway?'使用 Magpie 指定模型':'使用自填接口'
 const text=on&&group?'在 Magpie 中调整组成员即可切换模型。':
  gateway?'填写 group/kaisailu 后可在 Magpie 中调整模型。':'填入兼容接口的基础地址、模型和协议。'
 msg.querySelector('b').textContent=label
 msg.querySelector('small').textContent=text
 for(const panel of fields(form,'.route-inputs')){
   for(const item of fields(panel,'input,select,button'))if(!item.hasAttribute('aria-busy'))item.disabled=panel.hidden
 }
}
export function renderPreferences(form,edit=false){
 if(!form||!draftable.has(form.dataset.form))return
 const kind=form.dataset.form
 if(kind==='profile')renderProfile(form)
 if(kind==='ai')annotateRoute(form)
 if(!settingsRoot()?.contains(form))return
 if(edit){
   if(changed(form))forms.set(kind,form)
   else forms.delete(kind)
 }
 reflectDraft(form)
}
export function mountPrefs(){
 const holder=settingsRoot()
 if(!holder)return
 const published=holder.querySelector('form[data-form]')
 if(!published){reflectDraft(null);return}
 const draft=forms.get(published.dataset.form)
 if(draft&&draft!==published)published.replaceWith(draft)
 const form=draft||published
 const controls=form.querySelector('.form-end')
 if(controls&&!controls.querySelector('[data-act=discardPrefs]')){
   const reset=document.createElement('button')
   reset.type='button'
   reset.dataset.act='discardPrefs'
   reset.className='link quiet'
   reset.textContent='放弃更改'
   controls.append(reset)
   const error=document.createElement('p')
   error.className='save-error'
   error.setAttribute('role','alert')
   error.hidden=true
   controls.append(error)
 }
 renderPreferences(form)
}
export function reflectErrors(form,message){
 const node=form.querySelector('.save-error')
 if(node){node.textContent=message;node.hidden=!message}
}
