function compositeRow(buf,j,w,lo,hi,px,inv,alpha,A,v,z,red,green,blue){
    for(let i=lo,offset=(j*w+lo)*4;i<=hi;i++,offset+=4){
     const tr=1-buf[offset+3]
     if(tr<=.0001)continue
     const dx=(i-px)*inv
     const op=Math.min(.999,alpha*Math.exp(-((A*dx+v)*dx+z)))
     if(op<1/255)continue
     const vis=op*tr
     if(tr-vis<=.0001){buf[offset+3]=1;continue}
     buf[offset]+=vis*red;buf[offset+1]+=vis*green;buf[offset+2]+=vis*blue;buf[offset+3]+=vis
    }
}
// Three consecutive cubics, 64 samples per segment. Keep the original sample
// positions and opacity at every zoom. Coordinates are in source canvas units.
function sample(P,independent=false){
 const curves=[]
 for(let i=0;i<P.length;i+=28){
  const p=P.subarray(i,i+28),pts=[],white=(p[20]+p[21]+p[22])/3>.95
  for(let seg=0;seg<3;seg++){
   const k=6*seg
   for(let j=0;j<64;j++){
    const t=.007+.986*j/63,u=1-t
    const coord=h=>512.5+512*(u*u*u*p[h]+3*t*u*u*p[h+2]+3*t*t*u*p[h+4]+t*t*t*p[h+6])
    pts.push([coord(k),coord(k+1),p[23+seg]])
   }
  }
  const splats=[]
  for(let j=0;j<192;j++){
   const [a,b,alpha]=pts[j]
   if(alpha<1/255)continue
   const k=(j===191||independent&&j%64===63)?j-1:j, m=j+(j%64===0?1:j%64===63?-1:0)
   const angle=Math.atan2(pts[m+1][1]-pts[m-1][1],pts[m+1][0]-pts[m-1][0])
   const sx=Math.hypot(pts[k][0]-pts[k+1][0],pts[k][1]-pts[k+1][1])+.5,sy=p[26]
   if(sy===0)continue
   const c=Math.cos(angle),s=Math.sin(angle),A=.5/(sx*sx),B=.5/(sy*sy)
   const limit=Math.sqrt(2*Math.log(255*alpha))
   splats.push([a,b,alpha,c*c*A+s*s*B,2*c*s*(A-B),s*s*A+c*c*B,
     limit*Math.hypot(c*sx,s*sy),limit*Math.hypot(s*sx,c*sy),Math.floor(j/64)])
  }
  curves.push({id:i/28,rgb:p.subarray(20,23),depth:p[27],white,splats})
 }
 return curves.sort((a,b)=>a.depth-b.depth)
}
function renderGS(c,hide,cx,cy,s,curves,transparent=false){
 const w=c.width,h=c.height,ctx=c.getContext("2d"),img=ctx.createImageData(w,h)
 const buf=new Float32Array(w*h*4),left=w/2-cx*s-.5,top=h/2-cy*s-.5
 const x0=Math.max(0,Math.ceil(left)),y0=Math.max(0,Math.ceil(top))
 const x1=Math.min(w,Math.ceil(left+1024*s)),y1=Math.min(h,Math.ceil(top+1024*s))
 const inv=1/s
 for(const curve of curves){
  if(hide&&curve.white)continue
  const [red,green,blue]=curve.rgb
  for(let index=0;index<curve.splats.length;index++){
   const q=curve.splats[index],a=q[0],b=q[1],alpha=q[2],A=q[3],B=q[4],C=q[5],rx=q[6],ry=q[7]
   const px=a*s+left,py=b*s+top
   const l=Math.max(x0,Math.ceil(px-rx*s)),r=Math.min(x1-1,Math.floor(px+rx*s))
   const t=Math.max(y0,Math.ceil(py-ry*s)),d=Math.min(y1-1,Math.floor(py+ry*s))
   if(l>r||t>d)continue
   // Intersect each scanline with the actual cutoff ellipse. The original
   // rectangular bound can be very wide on long, thin diagonal splats.
   const extent=Math.log(255*alpha)
   for(let j=t;j<=d;j++){
    const dy=(j-py)*inv,v=B*dy,z=C*dy*dy
    const center=-v/(2*A),radius=Math.sqrt(Math.max(0,center*center+(extent-z)/A))
    const lo=Math.max(l,Math.floor(px+(center-radius)*s))
    const hi=Math.min(r,Math.ceil(px+(center+radius)*s))
    compositeRow(buf,j,w,lo,hi,px,inv,alpha,A,v,z,red,green,blue)
   }
  }
 }
 for(let i=0;i<buf.length;i+=4){
  if(transparent){
   const alpha=buf[i+3]
   if(alpha>0){
    for(let j=0;j<3;j++)img.data[i+j]=255*buf[i+j]/alpha
    img.data[i+3]=255*alpha
   }
   continue
  }
  const white=1-buf[i+3]
  for(let j=0;j<3;j++)img.data[i+j]=Math.floor(255*(buf[i+j]+white))
  img.data[i+3]=255
 }
 ctx.putImageData(img,0,0)
}

// Per-pixel change from removing one curve in standard alpha compositing.
// Only store pixels touched by a splat. Ignore the rasterizer's early stop.
function contributions(curves, x0=0, y0=0, w=1024, h=1024) {
 const n=w*h, transmit=new Float64Array(n).fill(1), opacity=new Float64Array(n)
 const behind=new Float64Array(n).fill(1), layers=[]
 for(const curve of curves){
  const pixels=[]
  for(const [a,b,alpha,A,B,C,rx,ry] of curve.splats){
   const x=a-.5-x0,y=b-.5-y0
   const l=Math.max(0,Math.ceil(x-rx)),r=Math.min(w-1,Math.floor(x+rx))
   const t=Math.max(0,Math.ceil(y-ry)),d=Math.min(h-1,Math.floor(y+ry))
   for(let j=t;j<=d;j++){
    const dy=j-y
    for(let i=l;i<=r;i++){
     const dx=i-x,op=Math.min(.999,alpha*Math.exp(-((A*dx+B*dy)*dx+C*dy*dy)))
     if(op<1/255)continue
     const q=j*w+i
     if(!opacity[q])pixels.push(q)
     opacity[q]+=(1-opacity[q])*op
    }
   }
  }
  const alpha=new Float64Array(pixels.length),effect=new Float64Array(pixels.length)
  pixels.forEach((q,i)=>{
   alpha[i]=opacity[q]; opacity[q]=0
   effect[i]=transmit[q]*alpha[i]
   transmit[q]*=1-alpha[i]
  })
  layers.push({curve,pixels,alpha,effect})
 }
 for(let k=layers.length-1;k>=0;k--){
  const {curve,pixels,alpha,effect}=layers[k], [r,g,b]=curve.rgb
  const gray=.299*r+.587*g+.114*b
  pixels.forEach((q,i)=>{
   const delta=gray-behind[q]
   effect[i]*=Math.abs(delta)
   behind[q]+=alpha[i]*delta
  })
 }
 return layers
}
