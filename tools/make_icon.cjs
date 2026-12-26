const {chromium}=require(process.env.KSL_PLAYWRIGHT||'playwright')
const fs=require('node:fs'),path=require('node:path')
const web=path.join(__dirname,'../app/web')
;(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome',args:['--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--mute-audio']})
 try{
  const page=await browser.newPage({offline:true})
  const sizes=[16,24,32,48,64,128,256]
  const inputs=await page.evaluate(async ({src,sizes})=>{
    const result=[]
    for (const n of sizes) {
      const node=new Image()
      node.src='data:image/svg+xml;charset=utf8,'+encodeURIComponent(src.replace('width="64" height="64"','width="'+n+'" height="'+n+'"'))
      await node.decode()
      const canvas=document.createElement('canvas');canvas.width=canvas.height=n
      canvas.getContext('2d').drawImage(node,0,0,n,n)
      result.push(canvas.toDataURL().split(',')[1])
    }
    return result
  },{src:fs.readFileSync(path.join(web,'mark.svg'),'utf8'),sizes})
  const images=inputs.map(x=>Buffer.from(x,'base64'))
  const header=Buffer.alloc(6+sizes.length*16)
  header.writeUInt16LE(1,2);header.writeUInt16LE(sizes.length,4)
  let cursor=header.length
  sizes.forEach((n,i)=>{
    let offset=6+i*16
    header[offset]=header[offset+1]=n%256
    header.writeUInt16LE(1,offset+4);header.writeUInt16LE(32,offset+6)
    header.writeUInt32LE(images[i].length,offset+8);header.writeUInt32LE(cursor,offset+12)
    cursor+=images[i].length
  })
  fs.writeFileSync(path.join(web,'icon.ico'),Buffer.concat([header,...images]))
  console.log('ICO',cursor,'bytes',sizes.join(', '))
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})
