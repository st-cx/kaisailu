// Render only the preview for visible rows. Originals and their paths stay outside the database.
const memory=new Map()
let request
let prefs={skin:document.documentElement.dataset.skin||'carbon',show:true,covers:{},limit:36}
export const current=()=>prefs
export const picture=key=>prefs.show&&Object.hasOwn(prefs.covers,key)&&prefs.covers[key]

export function installAlbum(send){
 request=send
 return request('appearance').then(apply).catch(()=>{})
}

function apply(next){
 prefs=next
 document.documentElement.dataset.skin=prefs.skin
 document.querySelector('meta[name=theme-color]').content=prefs.skin==='folio'?'#48252c':'#191a1d'
 if(!prefs.show)memory.clear()
 return prefs
}

export async function updateAlbum(data){
 const next=await request('appearance',data)
 if(data.event)memory.clear()
 return apply(next)
}

async function source(id,thumb){
 const digest=prefs.covers[id]?.digest
 if(!digest)return ''
 const size=thumb?'thumb':'plate'
 const key=[id,size,digest].join(':')
 if(!memory.has(key)){
   const item=request('cover?id='+encodeURIComponent(id)+'&size='+size+'&digest='+digest)
      .then(result=>result.src).catch(()=>{memory.delete(key);return ''})
   memory.set(key,item)
   if(memory.size>20)memory.delete(memory.keys().next().value)
 }
 return memory.get(key)
}

function loadPreview(el){
 const key=el.dataset.key
 source(key,!el.classList.contains('plate')).then(src=>{
   if(!src||!el.isConnected||key!==el.dataset.key)return
   const img=new Image()
   img.alt='';img.decoding='async'
   img.src=src
   el.replaceChildren(img)
 })
}

const observer=new IntersectionObserver(entries=>{
 for(const item of entries){
  if(!item.isIntersecting)continue
  observer.unobserve(item.target)
  loadPreview(item.target)
 }
},{rootMargin:'75px'})
customElements.define('event-preview',class extends HTMLElement {
 connectedCallback(){if(this.classList.contains('plate'))loadPreview(this);else observer.observe(this)}
 disconnectedCallback(){observer.unobserve(this)}
})

function encode(bitmap,edge,max,quality){
 const ratio=Math.min(1,edge/Math.max(bitmap.width,bitmap.height))
 const can=document.createElement('canvas')
 can.width=Math.max(1,Math.round(bitmap.width*ratio))
 can.height=Math.max(1,Math.round(bitmap.height*ratio))
 const ctx=can.getContext('2d',{alpha:false})
 ctx.fillStyle='#262629'
 ctx.fillRect(0,0,can.width,can.height)
 ctx.imageSmoothingQuality='high'
 ctx.drawImage(bitmap,0,0,can.width,can.height)
 // Re-encode pixels only. No file names, location tags or EXIF.
 while(quality>.38){
   const content=can.toDataURL('image/jpeg',quality).split(',')[1]
   if(content&&content.length<max*4/3)return content
   quality-=.09
 }
 if(edge>840)return encode(bitmap,840,max,.72)
 throw Error('这张图片太大，请换一张')
}

export async function preparePhoto(file){
 if(!file||!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>40*1024*1024)
  throw Error('请选择 40 MB 以内的 JPG、PNG 或 WebP 图片')
 const magic=new Uint8Array(await file.slice(0,12).arrayBuffer())
 if(!(magic[0]===255&&magic[1]===216||magic[0]===137&&magic[1]===80&&magic[2]===78&&magic[3]===71||
    String.fromCharCode(...magic.slice(0,4))==='RIFF'&&String.fromCharCode(...magic.slice(8,12))==='WEBP'))
  throw Error('文件内容和图片格式不符')
 const bitmap=await createImageBitmap(file).catch(()=>{throw Error('无法读取图片，请换一张')})
 try{
   return {plate:encode(bitmap,1280,384*1024,.86),thumb:encode(bitmap,208,32*1024,.79)}
 }finally{bitmap.close()}
}
