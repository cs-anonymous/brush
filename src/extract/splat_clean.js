// Measure a segment's actual effect on the composited sheet. Keep the exact
// endpoint sampling of the trained chain when measuring each of its parts.
const fs=require('node:fs')
for(const key of process.argv.slice(2)){
 const P=new Float32Array(new Uint8Array(fs.readFileSync(key+'.bin')).buffer)
 const pieces=sample(P).flatMap(c=>[0,1,2].map(seg=>({
  ...c,seg,splats:c.splats.filter(q=>q[8]===seg)
 })))
 const rows=[]
 for(const {curve,pixels,effect} of contributions(pieces)){
  const {id,seg,white}=curve
  let peak=0,mass=0,xmin=1024,ymin=1024,xmax=-1,ymax=-1
  pixels.forEach((p,i)=>{
   const a=effect[i]
   mass+=a;peak=Math.max(peak,a)
   if(a<4/255)return
   const x=p%1024,y=p>>10
   xmin=Math.min(xmin,x);xmax=Math.max(xmax,x)
   ymin=Math.min(ymin,y);ymax=Math.max(ymax,y)
  })
  const span=xmax<0?0:Math.hypot(xmax-xmin+1,ymax-ymin+1)
  rows.push({id,seg,white,peak,mass,span})
 }
 fs.writeFileSync(key+'-segments.json',JSON.stringify(rows))
}
