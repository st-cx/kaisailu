// Draft self-checks belong to one notice and one version of the saved answers.
// The server still makes every eligibility decision. Never promote a draft to eligibility.
const edits=new Map()
const signature=check=>JSON.stringify([check.token,check.rows.map(x=>[x.key,x.text,x.value])])
export function localAnswers(d){
 const check=d.check
 const pending=edits.get(d.key)
 if(!pending)return null
 if(check?.rows?.length&&pending.signature===signature(check))return pending.fields
 edits.delete(d.key)
 return null
}
export function clearAnswers(key){edits.delete(key)}
export function tallyAnswers(d,form,save=false){
 const rows=d.check?.rows
 if(!rows?.length||!form)return
 const fields=Object.fromEntries(new FormData(form))
 const bad=rows.filter(x=>fields[x.key]==='no').length
 const todo=rows.filter(x=>!['yes','no'].includes(fields[x.key])).length
 const modified=rows.some(x=>fields[x.key]!==x.value)
 if(save){
   edits.delete(d.key)
   if(modified){
     edits.set(d.key,{signature:signature(d.check),fields})
     if(edits.size>10)edits.delete(edits.keys().next().value)
   }
 }
 const counter=form.querySelector('[data-counter]')
 const progress=form.querySelector('progress')
 const tip=form.querySelector('[data-check-hint]')
 if(counter)counter.textContent=bad?bad+' 项不符'+(todo?'，'+todo+' 项待确认':''):todo?'还有 '+todo+' 项待确认':modified?'已选完，待更新判断':d.check.complete?'已确认':'已选完'
 if(progress)progress.value=rows.length-todo
 if(tip)tip.textContent=modified?'还没保存，更新后会重新判断。':bad?'有不符项，先查看下面的处理建议。':'规则或学籍变化后需要重新核对。'
 form.toggleAttribute('data-edited',modified)
 for(const row of form.querySelectorAll('.verify-row')){
    const selected=row.querySelector('input:checked')?.value||'unknown'
    row.dataset.answer=selected
    row.querySelector('.bad').hidden=selected!=='no'
 }
 const undo=form.querySelector('[data-act=discardCheck]')
 if(undo)undo.hidden=!modified
 const tab=document.querySelector('#sheet .tabs [data-id=verdict]')
 if(tab)tab.toggleAttribute('data-draft',modified)
}
export function stageTime(d,value){
 if(value===d.deadline&&d.display_deadline)return d.display_deadline
 return value
}
export function localTopics(question){
 const q=question.trim().replace(/\s+/g,'')
 const patterns={
  eligibility:/资格|能否参加|能不能参加|现在能参加|能参加吗|可不可以|可以参加|为什么|条件|学籍|能报|可报|报得了|参加吗|报名吗|我能|限制|年级|专业|学位|符合/,
  people:/队友|人数|个人赛|导师|老师|组队|同校|跨校|几人/,
  cost:/价格|多少钱|收费|费用|免费|要钱|交钱|报名费|花费|自费|付费/,
  schedule:/什么时间|什么时候|落在|何时|截止|时间|校赛|国赛|省赛|校内|省级|全国赛|期限|哪天|日期|节点|几号|缴费|日程|赛程|几点|报名时间|哪月/,
  budget:/够不够|来得及|赶得上|时间够|多久|工时|小时|投入|工作量|几天|多长时间|每周/,
  materials:/准备|提交|材料|作品要求|报名表|计划书|怎么做|成品|交什么|文件|交件|怎么报|怎么参加|格式|清单|要交|交付/,
  reuse:/旧|项目|复用|原作|版权|授权|借鉴|改编|拿去|用什么|现有|能用|有作品|哪个作品/,
  change:/变|调整|影响|延期|重排|新通知|新规|改了|改什么|修订|推迟/,
  rubric:/评分|权重|看重|指标|分值|评委|标准|怎么评|评审/,
  cases:/获奖|历届|往年|例子|案例|一等奖|金奖/,
  entry:/原文|官网|出处|入口|网址|链接|在哪|哪里|报名方式|证明|通知内容/
 }
 const found=Object.entries(patterns).filter(([,re])=>re.test(q)).map(([key])=>key)
 if(!found.length&&/报名|参加|参赛|要求|能不能|可以吗/.test(q))found.push('eligibility')
 if(!found.length&&/作品/.test(q))found.push('reuse')
 return found
}
