// The editable archive retains BGa2. SVG uses vector bands for the pen falloff.
import {walk,inkColor,canvas,viewport} from "./engine.js";

export function save(blob, filename) {
  const link=document.createElement("a");
  link.href=URL.createObjectURL(blob);
  link.download=filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(()=>URL.revokeObjectURL(link.href),10000);
}

const num=n=>String(Math.round(n*1000)/1000);
const xy=(x,y)=>num(x)+" "+num(y);
const hex=v=>Math.round(v).toString(16).padStart(2,"0");
function path(pic,rings){
  let d="";
  walk(rings,pic.edges,{
    moveTo(x,y){d+="M"+xy(x,y);},
    lineTo(x,y){d+=" "+xy(x,y);},
    closePath(){d+="Z";}
  });
  return d;
}
function penBands(pen){
  const result=[];
  for(const [start,end] of pen.runs){
    const p=pen.samples;
    for(let i=start;i<Math.max(start+1,end);i+=24){
      const stop=Math.min(end,i+24),mid=(i+stop)>>1;
      const c=inkColor(pen.colors,p[mid][2]);
      const shape=[],a=p[mid][4]*c[3]/255;
      let previous=0;
      for(let j=0;j<5;j++){
        const f=pen.core+(1-pen.core)*(1-j/5);
        const target=a*Math.exp(-.5*(2.8*(.9-j/5))**2);
        const opacity=(target-previous)/(1-previous);
        previous=target;
        if(opacity<.002)continue;
        const left=[],right=[];
        for(let k=i;k<=stop;k++){
          if(k>i&&k<stop&&((k-i)%3))continue;
          const before=p[Math.max(start,k-1)],after=p[Math.min(end,k+1)];
          const angle=Math.atan2(after[1]-before[1],after[0]-before[0]);
          const [x,y,,r]=p[k],dx=Math.sin(angle)*r*f,dy=-Math.cos(angle)*r*f;
          left.push(xy(x+dx,y+dy));right.push(xy(x-dx,y-dy));
        }
        const tip=(pt,on)=>on?"A"+xy(pt[3]*f,pt[3]*f)+" 0 0 1 ":"L";
        const rev=right.reverse();
        const d="M"+left.join(" ")+tip(p[stop],stop===end&&end===p.length-1)+rev[0]+(rev.length>1?"L"+rev.slice(1).join(" "):"")+tip(p[i],i===start&&i===0)+left[0]+"Z";
        shape.push('<path opacity="'+num(opacity)+'" d="'+d+'"/>');
      }
      result.push('<g fill="#'+c.slice(0,3).map(hex).join("")+'">'+shape.join("")+'</g>');
    }
  }
  return '<g id="pen-'+(pen.id+1)+'">'+result.join("")+'</g>';
}

export function svg(pic){
  const [x,y,r,b]=pic.obj.box, w=r-x,h=b-y;
  const defs=[],groups=[];
  for(const key of ["base","shadow","highlight"]){
    const paths=[];
    for(const item of pic.byLayer[key]){
      const p=item.data, id="paint-"+item.id;
      let c=p.colors[0].slice(0,7),opacity="";
      if(p.kind==="solid"){
        if(p.colors[0].length===9)opacity=' fill-opacity="'+num(parseInt(p.colors[0].slice(-2),16)/255)+'"';
      }else{
        const [u,v,s,t,angle]=p.axis;
        const stops=p.colors.map((c,i)=>'<stop offset="'+num(i/(p.colors.length-1))+'" stop-color="'+c.slice(0,7)+'" stop-opacity="'+(c.length>7?num(parseInt(c.slice(-2),16)/255):1)+'"/>').join("");
        const type=p.kind+"Gradient";
        const axis=p.kind==="linear"?'x1="'+u+'" y1="'+v+'" x2="'+s+'" y2="'+t+'"':'cx="0" cy="0" r="1" gradientTransform="translate('+u+' '+v+') rotate('+num(angle*180/Math.PI)+') scale('+s+' '+t+')"';
        defs.push('<'+type+' id="'+id+'" gradientUnits="userSpaceOnUse" '+axis+'>'+stops+'</'+type+'>');
        c="url(#"+id+")";
      }
      paths.push('<path id="fill-'+(item.id+1)+'" d="'+path(pic,item.rings)+'" fill="'+c+'"'+opacity+(key==="base"?' stroke="'+c+'" stroke-width=".6" stroke-linejoin="round"':"")+'/>');
    }
    groups.push('<g id="'+key+'">'+paths.join("")+'</g>');
  }
  const soft=pic.feather.map(({sigma,rings},i)=>{
    const id="soft"+i,clip="clip"+i;
    defs.push('<clipPath id="'+clip+'"><path clip-rule="evenodd" d="'+path(pic,rings)+'"/></clipPath>');
    defs.push('<filter id="'+id+'" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="'+sigma+'"/><feComponentTransfer><feFuncA type="linear" slope="255"/></feComponentTransfer></filter>');
    return '<g clip-path="url(#'+clip+')"><g filter="url(#'+id+')"><use href="#paints" clip-path="url(#'+clip+')"/></g></g>';
  });
  return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[x,y,w,h].join(" ")+'" width="'+w+'" height="'+h+'" fill-rule="evenodd"><title>Brush Studio</title><defs>'+defs.join("")+'</defs><g id="paints">'+groups.join("")+'</g>'+soft.join("")+'<g id="ink">'+pic.strokes.map(penBands).join("")+'</g></svg>';
}

export function download(pic, label, kind, opts){
  if(kind==="project")return save(new Blob([JSON.stringify(pic.obj)],{type:"application/json"}),label+".brush.json");
  if(kind==="ink")return save(new Blob([pic.obj.stroke.b6a],{type:"text/plain"}),label+".brush");
  if(kind==="paint")return save(new Blob([Uint8Array.from(atob(pic.obj.stroke.paint),c=>c.charCodeAt(0))]),label+".paint");
  if(kind==="svg")return save(new Blob([svg(pic)],{type:"image/svg+xml"}),label+".svg");
  const [x,y,r,b]=pic.obj.box;
  const target=canvas(2*(r-x),2*(b-y));
  pic.draw(target,viewport(pic.obj.box,target.width,target.height),opts);
  target.toBlob(blob=>save(blob,label+".png"),"image/png");
}
