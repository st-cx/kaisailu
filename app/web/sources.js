// Source coverage uses the last observation per eligible site. Execution history counts every attempt.
export const groups={content:'有相关内容',no_recent:'往期或无匹配',blocked:'访问或核验受阻',unseen:'尚未检查'}
const actual=r=>r.bucket!=='excluded'
export function sourceOptions(registry,tab,names){
 const stats={}
 for(const row of registry.sources.filter(actual))stats[row.status]=(stats[row.status]||0)+1
 const rank=obj=>Object.entries(obj).sort((a,b)=>b[1]-a[1])
 const kinds=(x,prefix='')=>Object.fromEntries(rank(x).map(([key,n])=>[prefix+key,(registry.labels[key]||key)+' '+n]))
 if(tab==='monitor')return {'全部':'所有来源',verify:'报名核验',...groups,campus:'校内公开来源',index:'公告目录',article:'单份通知',own:'我的来源',exceptions:'需要复核',paused:'已停用',...kinds(stats,'result-')}
 if(tab==='docs')return {'全部':'全部材料',local:'本机导入',content:'有正文',bare:'只有标题',revised:'有新版本',unread:'我还没读',...names}
 if(tab==='reviews'){
  const tags={}
  for(const review of registry.reviews)tags[review.category]=(tags[review.category]||0)+1
  return {'全部':'所有复核意见',...Object.fromEntries(rank(tags).map(([key,n])=>[key,key+' '+n]))}
 }
 return {'全部':'所有结果',...kinds(registry.outcomes||{})}
}
export function sourceMatch(row,tab,kind){
 if(kind==='全部')return true
 if(tab==='monitor'){
   if(kind==='own')return row.origin==='user'
   if(kind==='paused')return !row.enabled
   if(kind==='exceptions')return row.bucket==='blocked'||(actual(row)&&row.status==='partial')
   if(kind.startsWith('result-'))return actual(row)&&row.status===kind.slice(7)
   return row.kind===kind||row.bucket===kind
 }
 if(tab==='docs')return row.kind===kind||kind==='local'&&row.local||kind==='content'&&row.can_read||
   kind==='bare'&&!row.can_read||kind==='revised'&&row.revision>1||kind==='unread'&&!row.reviewed
 return tab==='reviews'?row.category===kind:row.status===kind
}
export function blockedReasons(rows,labels){
 const summary=new Map()
 for(const row of rows){
   if(row.bucket!=='blocked')continue
   const label=labels[row.status]||'未完成'
   const entry=summary.get(row.status)||{id:'result-'+row.status,label,count:0}
   entry.count++
   summary.set(row.status,entry)
 }
 return [...summary.values()].sort((a,b)=>b.count-a.count)
}
export function chooseSourceTab(state,tab,reset={}){
 if(tab!==state.sourceTab)state.sourceFilters.set(state.sourceTab,{
   sourceQuery:state.sourceQuery,sourceKind:state.sourceKind,sourcePage:state.sourcePage
 })
 Object.assign(state,{sourceTab:tab,sourceQuery:'',sourceKind:'全部',sourcePage:30},state.sourceFilters.get(tab),reset)
}
