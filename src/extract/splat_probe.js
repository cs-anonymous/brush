// Node entry point, concatenated with the actual browser renderer.
const fs=require('node:fs')
for(const key of process.argv.slice(2)){
 const P=new Float32Array(new Uint8Array(fs.readFileSync(key+'.bin')).buffer)
 const layers=contributions(sample(P)),rows=[]
 for(const {curve,pixels,effect} of layers){
  const strong=[],id=curve.id
  let mass=0
  pixels.forEach((q,i)=>{
   mass+=effect[i]
   if(effect[i]>=16/255)strong.push(q)
  })
  rows[id]={id,white:curve.white,mass,strong}
 }
 fs.writeFileSync(key+'-effects.json',JSON.stringify(rows))
}
