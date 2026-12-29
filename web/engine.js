// The B6A codec is shared with the historical gallery renderer.
import {decodeLayer, spline, dist} from "./codec.js";

export const stages = [
  ["reference", "原图"], ["ink","线稿"], ["guides","围面"],
  ["base","底色"], ["shadow","阴影"], ["highlight","高光"], ["final","合成"],
];
export const layers = ["base","shadow","highlight","ink"];
export const names={base:"底色",shadow:"阴影",highlight:"高光",ink:"线稿"};
export const swatch = i => "hsl("+((i*137.508+201)%360)+" 66% 44%)";
const rgb = hex => hex.slice(1).match(/../g).map(x=>parseInt(x,16));
export function canvas(w,h) {
  const c=document.createElement("canvas"); c.width=w;c.height=h;
  return c;
}

function decodeInk(stroke) {
  const bytes = Uint8Array.from(atob(stroke.paint),c=>c.charCodeAt(0));
  if (String.fromCharCode(...bytes.slice(0,4))!=="BGa2") throw Error("需要 BGa2 笔触外观");
  let offset=4;
  const word=()=>bytes[offset++]|(bytes[offset++]<<8);
  const gaps=new Map();
  for(let n=word();n>0;n--){
    const i=word(), span=word();
    if(!gaps.has(i)) gaps.set(i,[]);
    gaps.get(i).push(span);
  }
  const rows=stroke.b6a.trimEnd().split("\n").slice(2);
  const list=decodeLayer("B6A",stroke.b6a).map(({points,width},id)=>{
    const w=rows[id].split("\t")[0].replace(/[YZ]/g,""), t=[0];
    for(let j=1;j<w.length-1;j+=2) t.push(2*("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWX".indexOf(w[j])+1));
    if(w.length>1)t.push(100);
    const core=bytes[offset++]/255, alpha=t.map(()=>bytes[offset++]/255);
    let j=0, length=0;
    const samples=spline(points).map(([x,y,s])=>{
      while(j+2<t.length&&t[j+1]<s)j++;
      const a=t.length===1?alpha[0]:alpha[j]+(alpha[j+1]-alpha[j])*(s-t[j])/(t[j+1]-t[j]);
      return [x,y,s/100,width(s),a];
    });
    const at=[0], runs=[];
    for(let k=1;k<points.length;k++) at.push(at.at(-1)+Math.max(3,Math.ceil(dist(points[k-1],points[k])/.7)));
    let start=0;
    for(const k of gaps.get(id)||[]){
      if(!(at[k]>start&&at[k+1]<samples.length-1)) throw Error("遮挡区间无效");
      runs.push([start,at[k]]);
      start=at[k+1];
    }
    runs.push([start,samples.length-1]);
    for(const [a,b] of runs) for(let i=a;i<b;i++) length+=dist(samples[i],samples[i+1]);
    return {id,samples,runs,core,length,points,colors:stroke.colors[id].map(rgb)};
  });
  if(offset!==bytes.length||list.length!==stroke.colors.length) throw Error("笔触外观和路径数量不匹配");
  return list;
}

function upper(p, t) {
  let l=0,h=p.length;
  while(l<h) { const m=(l+h)>>1; if(p[m][2]<=t) l=m+1; else h=m; }
  return l;
}

function edgePoints(obj, strokes) {
  const nodes=obj.nodes.map(([x,y])=>[x/obj.grid,y/obj.grid]);
  return obj.edges.map(([a,b,k,s,t])=>{
    const path=[nodes[a]];
    if(k>=0){
      const p=strokes[k].samples;
      const min=Math.min(s,t)/obj.arc,max=Math.max(s,t)/obj.arc;
      const inside=p.slice(upper(p,min),upper(p,max-1e-11));
      if(s>t)inside.reverse();
      for(const v of inside)path.push(v);
    } else {
      const p=obj.aux[-k-1], step=s<t?1:-1;
      for(let j=s+step;j!==t;j+=step)path.push([p[j*2]/obj.grid,p[j*2+1]/obj.grid]);
    }
    path.push(nodes[b]);
    return path;
  });
}

// Cancel internal twins and preserve the cyclic order at point contacts.
function outline(cells, indices) {
  if(indices.length===1)return cells[indices[0]];
  const next=new Map();
  for(const i of indices)for(const r of cells[i])
    for(let j=0;j<r.length;j++) next.set(r[j],r[(j+1)%r.length]);
  const active=new Set([...next.keys()].filter(a=>!next.has(-a)));
  const rings=[];
  for(const first of active){
    let a=first;
    const ring=[];
    do{
      if(!active.delete(a)) throw Error("填色环未闭合");
      ring.push(a);
      a=next.get(a);
      while(next.has(-a))a=next.get(-a);
    }while(a!==first);
    rings.push(ring);
  }
  return rings;
}

export function walk(rings, edges, g) {
  for(const ring of rings){
    let first=true;
    for(const id of ring){
      const p=edges[Math.abs(id)-1], step=id>0?1:-1;
      for(let i=id>0?0:p.length-1;i>=0&&i<p.length;i+=step){
        const [x,y]=p[i];
        if(first) g.moveTo(x,y);
        else if(i!==(step>0?0:p.length-1))g.lineTo(x,y);
        first=false;
      }
    }
    g.closePath();
  }
}
function shape(edges,rings) {
  const path=new Path2D();
  walk(rings,edges,path);
  return path;
}

function fillShape(g, item, useGradient, trim) {
  const p=item.data;
  g.save();
  let path=item.path;
  let style=p.colors[Math.floor((p.colors.length-1)*.5)];
  if(useGradient&&p.kind!=="solid"){
    if(p.kind==="linear"){
      style=g.createLinearGradient(...p.axis);
    }else{
      const [x,y,rx,ry,angle]=p.axis;
      const tx=new DOMMatrix().translate(x,y).rotate(angle*180/Math.PI).scale(rx,ry);
      // Inverse-transform the shared contour before applying the elliptical paint.
      path=new Path2D();
      path.addPath(item.path,tx.inverse());
      g.transform(tx.a,tx.b,tx.c,tx.d,tx.e,tx.f);
      style=g.createRadialGradient(0,0,0,0,0,1);
    }
    p.colors.forEach((c,i)=>style.addColorStop(i/(p.colors.length-1),c));
  }
  if(trim) {
    g.lineWidth=trim/(useGradient&&p.kind==="radial"?Math.max(p.axis[2],p.axis[3]):1);
    g.lineJoin="round";g.strokeStyle=style;g.stroke(path);
  } else {
    g.fillStyle=style;g.fill(path,"evenodd");
  }
  g.restore();
}

export function inkColor(colors,t){
  if(colors.length===1)return colors[0];
  const u=Math.min(1,Math.max(0,t))*(colors.length-1);
  const i=Math.min(Math.floor(u),colors.length-2);
  return colors[i].map((v,j)=>v+(colors[i+1][j]-v)*(u-i));
}

// Project each output pixel on the sampled centreline. Composite each pen
// once, even in overlaps of consecutive spans. Render only the viewport.
class Pens {
  constructor(view, strokes){
    this.view=view;
    this.strokes=strokes;
    const {w,h}=view;
    this.canvas=canvas(w,h);
    this.ctx=this.canvas.getContext("2d");
    this.image=this.ctx.createImageData(w,h);
    this.mask=new Float32Array(w*h);
    this.arc=new Float32Array(w*h);
    this.ids=[];
    this.cursor=0;
  }
  put(line, mode, from=0,to=1){
    const {k,tx,ty,w,h}=this.view, {mask,arc,ids}=this;
    const {samples:p,core}=line, f=2.8/(1-core);
    for(const [first,last] of line.runs){
      const lo=p[first],hi=p[last];
      if(hi[2]<from||lo[2]>to)continue;
      for(let i=first;i<Math.max(first+1,last);i++){
        const a=p[i], b=p[Math.min(i+1,last)];
        if(b[2]<from||a[2]>to)continue;
        const x=a[0]*k+tx-.5, y=a[1]*k+ty-.5, dx=(b[0]-a[0])*k,dy=(b[1]-a[1])*k;
        const inv=1/Math.max(1e-12,dx*dx+dy*dy), r=Math.max(a[3],b[3])*k;
        const l=Math.max(0,Math.ceil(x+Math.min(0,dx)-r)),
          right=Math.min(w-1,Math.floor(x+Math.max(0,dx)+r)),
          top=Math.max(0,Math.ceil(y+Math.min(0,dy)-r)),
          bottom=Math.min(h-1,Math.floor(y+Math.max(0,dy)+r));
        if(l>right||top>bottom)continue;
        for(let v=top;v<=bottom;v++)for(let u=l;u<=right;u++){
          const t=Math.min(1,Math.max(0,((u-x)*dx+(v-y)*dy)*inv));
          const s=a[2]+t*(b[2]-a[2]);
          if(s<from||s>to)continue;
          const rx=u-x-t*dx,ry=v-y-t*dy,d2=rx*rx+ry*ry;
          const radius=(a[3]+t*(b[3]-a[3]))*k;
          if(d2>=radius*radius)continue;
          if(first>0&&(u+.5-tx-k*lo[0])*(p[first+1][0]-lo[0])+(v+.5-ty-k*lo[1])*(p[first+1][1]-lo[1])<0)continue;
          if(last<p.length-1&&(u+.5-tx-k*hi[0])*(hi[0]-p[last-1][0])+(v+.5-ty-k*hi[1])*(hi[1]-p[last-1][1])>0)continue;
          const z=Math.max(0,Math.sqrt(d2)/radius-core)*f;
          const opacity=(a[4]+(b[4]-a[4])*t)*Math.exp(-.5*z*z), j=v*w+u;
          if(opacity>mask[j]){
            if(!mask[j])ids.push(j);
            mask[j]=opacity;arc[j]=s;
          }
        }
      }
    }
    const data=this.image.data;
    for(const j of ids){
      const d=4*j;
      if(mode==="color"){
        const c=inkColor(line.colors,arc[j]),a=mask[j]*c[3]/255;
        const back=data[d+3]/255*(1-a), alpha=a+back;
        for(let m=0;m<3;m++)data[d+m]=(c[m]*a+data[d+m]*back)/alpha;
        data[d+3]=alpha*255;
      }else data[d+3]+=mask[j]*(255-data[d+3]);
      mask[j]=0;
    }
    ids.length=0;
  }
  draw(mode){
    for(const s of this.strokes)this.put(s,mode);
    this.ctx.putImageData(this.image,0,0);
    return this.canvas;
  }
}

export function viewport(box,w,h,zoom=1,cx=null,cy=null) {
  const [x,y,u,v]=box;
  const k=Math.min(w/(u-x),h/(v-y))*zoom;
  return {w,h,k,tx:w/2-k*(cx??(x+u)/2),ty:h/2-k*(cy??(y+v)/2)};
}

export function start(g,v,box) {
  const [x,y,u,h]=box;
  g.setTransform(v.k,0,0,v.k,v.tx,v.ty);
  g.beginPath();g.rect(x,y,u-x,h-y);g.clip();
}

export class Picture {
  constructor(obj){
    if(obj.version!=="brush-studio/1")throw Error("工程版本不支持");
    this.obj=obj;
    this.strokes=decodeInk(obj.stroke);
    this.edges=edgePoints(obj,this.strokes);
    this.fills=obj.fills.map((data,id)=>{
      const rings=outline(obj.cells,data.cells);
      return {id,data,rings,path:shape(this.edges,rings)};
    });
    this.byLayer=Object.fromEntries(layers.map(k=>[k,this.fills.filter(f=>f.data.layer===k)]));
    this.feather=(obj.feather||[]).map(([sigma,ids])=>{
      const rings=outline(obj.cells,ids);
      let l=Infinity,r=-Infinity,t=Infinity,b=-Infinity;
      for(const ring of rings)for(const e of ring)for(const [x,y] of this.edges[Math.abs(e)-1]){
        l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
      }
      return {sigma,rings,path:shape(this.edges,rings),bounds:[l,t,r,b]};
    });
    this.cache={};
  }
  pick(x,y,layer="base"){
    const g=this.probe??=canvas(1,1).getContext("2d");
    return this.byLayer[layer]?.findLast(f=>g.isPointInPath(f.path,x,y,"evenodd"));
  }
  penImage(v,mode){
    const key=[v.k,v.tx,v.ty,v.w,v.h].join(",");
    if(this.cache.key!==key)this.cache={key};
    return this.cache[mode]??=new Pens(v,this.strokes).draw(mode);
  }
  draw(target,v,opts={}){
    const {stage="final",opacity={},gradients=true,selected=-1,numbered=false}=opts;
    const g=target.getContext("2d"),box=this.obj.box;
    g.clearRect(0,0,v.w,v.h);
    g.save();start(g,v,box);
    const [x,y,u,h]=box;
    g.fillStyle=stage==="shadow"?"#e5e5e5":stage==="highlight"?"#4e5058":"white";
    g.fillRect(x,y,u-x,h-y);
    if(stage==="reference"){
      if(opts.image)g.drawImage(opts.image,x,y,u-x,h-y);
    } else if(stage==="guides"){
      g.lineWidth=1.08/v.k;
      this.obj.edges.forEach((e,i)=>{
        g.strokeStyle=e[2]<0?"#ef6d37":"#107879";
        const p=this.edges[i];
        g.beginPath();g.moveTo(...p[0].slice(0,2));
        for(const q of p)g.lineTo(q[0],q[1]);
        g.stroke();
      });
    } else {
      for(const key of layers.slice(0,3)){
        const a=stage==="final"?opacity[key]??1:Number(key===stage);
        if(a<=0)continue;
        const fills=this.byLayer[key];
        g.globalAlpha=a;
        if(key==="base"&&a===1)for(const item of fills)fillShape(g,item,gradients,1.4/v.k);
        for(const item of fills)fillShape(g,item,gradients,0);
      }
      if(this.feather.length && opts.feather!==false && stage==="final" &&
        (opacity.base??1)===1) this.soften(g,v);
      if(stage==="final"||stage==="ink"){
        g.globalAlpha=stage==="final"?opacity.ink??1:1;
        if(numbered&&stage==="ink")this.trace(g,v);
        else if(g.globalAlpha){
          g.resetTransform();
          g.drawImage(this.penImage(v,stage==="ink"?"black":"color"),0,0);
        }
      }
    }
    g.restore();
    if(selected>=0&&this.fills[selected]){
      g.save();start(g,v,box);
      g.fillStyle="#ff795b30";g.strokeStyle="#ed5029";g.lineWidth=2/v.k;
      const p=this.fills[selected].path;
      g.fill(p,"evenodd");g.stroke(p);g.restore();
    }
    return target;
  }
  soften(g,v){
    // Clip before and after blurring, using unpremultiplied colour to
    // normalize the kernel near a contour. No image or extra mask in the file.
    const {k,tx,ty,w,h}=v;
    g.save();g.globalAlpha=1;
    for(const {sigma,path,bounds:[l,t,r,b]} of this.feather){
      const x=Math.max(0,Math.floor(tx+l*k)-1), y=Math.max(0,Math.floor(ty+t*k)-1);
      const width=Math.min(w,Math.ceil(tx+r*k)+1)-x,height=Math.min(h,Math.ceil(ty+b*k)+1)-y;
      if(width<=0||height<=0)continue;
      const s=Math.min(1,9/(sigma*k));
      const dw=Math.ceil(width*s),dh=Math.ceil(height*s);
      const cut=canvas(dw,dh).getContext("2d"),blur=canvas(dw,dh).getContext("2d",{willReadFrequently:true});
      cut.setTransform(k*s,0,0,k*s,(tx-x)*s,(ty-y)*s);cut.clip(path,"evenodd");
      cut.resetTransform();cut.drawImage(g.canvas,x,y,width,height,0,0,width*s,height*s);
      blur.filter="blur("+(s*sigma*k)+"px)";
      blur.drawImage(cut.canvas,0,0);
      const img=blur.getImageData(0,0,dw,dh);
      for(let j=3;j<img.data.length;j+=4)if(img.data[j])img.data[j]=255;
      blur.putImageData(img,0,0);
      g.save();g.clip(path,"evenodd");g.resetTransform();
      g.drawImage(blur.canvas,0,0,width*s,height*s,x,y,width,height);g.restore();
    }
    g.restore();
  }
  trace(g,v){
    g.lineCap="round";g.lineJoin="round";
    this.strokes.forEach(({runs,samples},id)=>{
      g.strokeStyle=swatch(id);
      g.lineWidth=Math.max(1.2/v.k,1.6);
      for(const [a,b] of runs){
        g.beginPath();g.moveTo(samples[a][0],samples[a][1]);
        for(let i=a+1;i<=b;i++)g.lineTo(samples[i][0],samples[i][1]);
        g.stroke();
      }
    });
  }
}

// Each key frame contains a prefix of the real Stroke and Fill commands.
// The time allocated to a pen is proportional to the square root of its length.
export class Replay {
  constructor(pic, view) {
    this.pic=pic;
    this.view=view;
    const {w,h}=view;
    this.done=canvas(w,h);
    this.paper=canvas(w,h);
    this.pens=new Pens(view,pic.strokes);
    this.cuts=[];
    let n=0;
    for(const s of pic.strokes) this.cuts.push(n+=Math.sqrt(s.length+16));
    this.cuts=this.cuts.map(d=>d/n);
    this.inkEnd=pic.strokes.length?.38:0;
    this.beats=[];
    const ratios={base:.49,shadow:.29,highlight:.22};
    const available=layers.slice(0,3).filter(k=>pic.byLayer[k].length);
    const sum=available.reduce((n,k)=>n+ratios[k],0);
    let t=this.inkEnd;
    for(const k of available){
      const dt=(.96-this.inkEnd)*ratios[k]/sum;
      const list=pic.byLayer[k];
      list.forEach((item,i)=>this.beats.push({item,t:t+dt*i/list.length,dt:dt/list.length}));
      t+=dt;
    }
    this.track=[...(this.inkEnd?[{key:"ink",start:0,end:this.inkEnd}]:[])];
    for(const key of available){
      const a=this.beats.filter(b=>b.item.data.layer===key);
      this.track.push({key,start:a[0].t,end:a.at(-1).t+a.at(-1).dt});
    }
    this.track.at(-1).end=1;
    pic.draw(this.done,view);
    this.reset();
  }
  reset(){
    this.stroke=0;
    this.count=0;
    this.last=0;
    this.pens.image.data.fill(0);
    const g=this.paper.getContext("2d"),box=this.pic.obj.box;
    g.clearRect(0,0,this.view.w,this.view.h);
    g.save();start(g,this.view,box);g.fillStyle="white";g.fillRect(box[0],box[1],box[2]-box[0],box[3]-box[1]);g.restore();

  }
  status(t){
    if(t>=.96)return {layer:"final",tag:"合成完成",n:this.pic.fills.length};
    if(t<this.inkEnd){
      const i=this.cuts.findIndex(frac=>frac>=t/this.inkEnd);
      return {layer:"ink",tag:"第 "+(i+1)+" / "+this.cuts.length+" 笔",n:i};
    }
    const a=this.beats.findLast(b=>b.t<=t)||this.beats[0];
    return {layer:a.item.data.layer,tag:"Fill "+(a.item.id+1)+" / "+this.beats.length,n:a.item.id};
  }
  draw(target,t){
    const g=target.getContext("2d");
    const {w,h}=this.view;
    if(t<this.last)this.reset();
    this.last=t;
    g.clearRect(0,0,w,h);
    if(t>=1){g.drawImage(this.done,0,0);return;}
    g.save();start(g,this.view,this.pic.obj.box);g.resetTransform();
    if(t<this.inkEnd){
      g.drawImage(this.paper,0,0);
      const frac=t/this.inkEnd;
      while(this.cuts[this.stroke]<=frac){
        this.pens.put(this.pic.strokes[this.stroke++],"black");
      }
      this.pens.ctx.putImageData(this.pens.image,0,0);
      g.drawImage(this.pens.canvas,0,0);
      const prev=this.cuts[this.stroke-1]||0;
      const current=this.pic.strokes[this.stroke];
      if(current&&frac>prev){
        // Only the current incomplete pen is transient, including its gaps.
        const part=this.partial??=new Pens(this.view,[]);
        part.image.data.fill(0);
        part.put(current,"black",0,(frac-prev)/(this.cuts[this.stroke]-prev));
        part.ctx.putImageData(part.image,0,0);
        g.drawImage(part.canvas,0,0);
      }
    }else{
      const p=this.paper.getContext("2d");
      p.save();start(p,this.view,this.pic.obj.box);
      while(this.count<this.beats.length){
        const {item,t:at,dt}=this.beats[this.count];
        if(t<at+dt)break;
        if(item.data.layer==="base")fillShape(p,item,true,1.1/this.view.k);
        fillShape(p,item,true,0);
        this.count++;
      }
      p.restore();
      g.drawImage(this.paper,0,0);
      const current=this.beats[this.count];
      if(current){
        g.save();start(g,this.view,this.pic.obj.box);
        g.globalAlpha=Math.min(1,Math.max(0,(t-current.t)/current.dt));
        fillShape(g,current.item,true,0);g.restore();
      }
      const a=Math.max(0,Math.min(1,(t-this.inkEnd)/.13));
      if(this.pic.strokes.length){
        g.globalAlpha=1-a;
        if(a<1)g.drawImage(this.pic.penImage(this.view,"black"),0,0);
        g.globalAlpha=a;
        if(a>0)g.drawImage(this.pic.penImage(this.view,"color"),0,0);
      }
      if(t>.96){g.globalAlpha=(t-.96)/.04;g.drawImage(this.done,0,0);}
    }
    g.restore();
  }
}
