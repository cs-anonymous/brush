import {icon} from "./icons.js";
import {Picture, Replay, layers, names, stages, canvas, viewport} from "./engine.js";
import {download} from "./export.js";

const $=id=>document.getElementById(id);
const all=selector=>[...document.querySelectorAll(selector)];
const number=n=>n.toLocaleString("en-US");
const indexOf=id=>gallery.items.findIndex(c=>c.id===id);
const label=k=>stages.find(s=>s[0]===k)[1];
const url=(id,file)=>"/api/gallery/"+encodeURIComponent(id)+"/"+file;
const element=(tag,cls,text)=>{
  const el=document.createElement(tag);
  if(cls)el.className=cls;
  if(text!=null)el.textContent=text;
  return el;
};
let gallery={items:[]},project=null,card=null,origin=null,original=null,page="studio",requestId=0;
let stage="final",opacity={},selection=-1,compare=false,view=null,center=null,zoom=1;
let player=null,playing=false,fraction=0,last=0,duration=20,token=0;
let toastTimer,frame=0;
function toast(message){
  clearTimeout(toastTimer);$("toast").hidden=false;$("toast").textContent=message;
  toastTimer=setTimeout(()=>$("toast").hidden=true,5200);
}
function setButton(el,pressed){el.setAttribute("aria-pressed",String(pressed));}
function options(){
  return {stage,opacity,selected:selection,image:origin,numbered:$("numbered").checked,
    gradients:$("gradients").checked,feather:$("feather").checked};
}
async function loadImage(src){
  const img=new Image();
  img.src=src;
  await img.decode();
  return img;
}
function visible(pageId){
  return page===pageId&&!$(pageId).hidden;
}

function show(){
  const id=location.hash.slice(1).split("/")[0]||"studio";
  page=["studio","upload","gallery","help","replay"].includes(id)?id:"studio";
  if(page!=="replay")pause();
  if(!project&&!gallery.items.length&&(page==="studio"||page==="replay"))page="upload";
  all("main>section").forEach(s=>s.hidden=s.id!==page);
  all("[data-page]").forEach(s=>{
    if(s.dataset.page===page)s.setAttribute("aria-current","page");
    else s.removeAttribute("aria-current");
  });
  $("export").disabled=!project;
  window.scrollTo(0,0);
  if(page==="studio"||page==="replay"){
    const key=location.hash.split("/")[1];
    if(key&&key!==card?.id&&indexOf(key)>=0){
      loadCard(gallery.items[indexOf(key)]);return;
    }
    if(!project){
      loadCard(gallery.items.find(c=>c.id==="8659492")||gallery.items[0]);return;
    }
    if(page==="studio")schedule();
    else makeReplay(true);
  }
  if(page==="gallery")listCards();
}
function openCard(info){
  const hash="#studio/"+info.id;
  if(location.hash===hash)show();else location.hash=hash;
}
async function loadCard(info){
  const stamp=++requestId;
  $("busy").hidden=false;
  pause();
  try{
    const [obj,ref]=await Promise.all([
      fetch(url(info.id,"project.json")).then(r=>{if(!r.ok)throw Error();return r.json();}),
      loadImage(url(info.id,"reference.png"))
    ]);
    if(stamp!==requestId)return;
    assign(info,obj,ref);
  }catch(e){
    if(stamp===requestId)toast("无法打开这幅作品，请重试或选择其他作品。");
    console.error(e);
  }finally{
    if(stamp===requestId)$("busy").hidden=true;
  }
}

function assign(info,obj,img){
  const picture=new Picture(obj);
  card=info;project=picture;origin=img;original=structuredClone(obj.fills);
  player=null;fraction=0;
  const i=indexOf(info.id),num=i<0?"":String(i+1).padStart(2,"0")+"　";
  $("filename").textContent=num+info.title;
  $("credit").textContent=info.artist?"@"+info.artist:info.dimensions?.join(" × ")||"";
  $("credit").removeAttribute("href");
  if(/^https?:\/\//.test(info.source))$("credit").href=info.source;
  $("next").disabled=$("prev").disabled=!gallery.items.length;
  $("titlePlay").textContent=info.title+" · 绘制回放";
  $("export").disabled=false;
  $("position").textContent=(obj.box[2]-obj.box[0])+" × "+(obj.box[3]-obj.box[1]);
  $("numbers").replaceChildren();
  for(const [title,value] of [["笔画",picture.strokes.length],["填色",obj.fills.length],["辅助笔",obj.aux.length-1]]){
    const item=element("div");item.append(element("b","",number(value)),element("small","",title));$("numbers").append(item);
  }
  reset(false);
  thumbs();
  if(visible("replay"))makeReplay(true);
}
function reset(revert=true){
  if(!project)return;
  if(revert)project.fills.forEach((item,i)=>item.data.colors=original[i].colors.slice());
  $("gradients").checked=$("feather").checked=true;
  $("numbered").checked=false;
  opacity=Object.fromEntries(layers.map(k=>[k,1]));
  zoom=1;center=null;compare=false;selection=-1;
  for(const el of all(".layer input")){
    el.value="100";updateLayer(el);
  }
  setStage("final");
  if(revert){thumbs();toast("已还原图层、颜色和视角");}
}
function setStage(next){
  stage=next;selection=-1;
  if(next==="reference")compare=false;
  $("status").textContent=next==="guides"?"青色 · 原笔　橙色 · 辅助笔":next==="final"?"矢量合成":label(next);
  $("compare").disabled=next==="reference";
  setButton($("compare"),compare);
  $("ink-colors").hidden=next!=="ink";
  $("feather").disabled=next!=="final"||!project?.feather.length;
  $("gradients").disabled=["guides","reference","ink"].includes(next);
  for(const b of all("#steps button"))setButton(b,b.dataset.step===next);
  for(const row of all(".layer"))row.classList.toggle("current",row.dataset.layer===next);
  picker();schedule();
}
function makeLayers(){
  for(const k of [...layers].reverse()){
    const row=element("div","layer");
    row.dataset.layer=k;
    row.innerHTML='<span></span><label><button>'+names[k]+'</button><small>100%</small><input type="range" min="0" max="100" value="100" aria-label="'+names[k]+'不透明度"></label><button class="eye" title="切换'+names[k]+'" aria-label="切换'+names[k]+'"></button>';
    const input=row.querySelector("input");
    input.oninput=()=>{
      updateLayer(input);
      if(stage!=="final")setStage("final");
      else schedule();
    };
    row.querySelector("label button").onclick=e=>{
      e.preventDefault();setStage(stage===k?"final":k);
    };
    row.querySelector(".eye").onclick=()=>{
      if(+input.value>0){input.dataset.before=input.value;input.value="0";}
      else input.value=input.dataset.before||"100";
      input.oninput();
    };
    $("layers").append(row);
  }
  for(const [key,title] of stages){
    const b=element("button");b.dataset.step=key;
    b.innerHTML='<div></div><span><b>0'+($("steps").childElementCount+1)+'</b>'+title+'</span>';
    b.onclick=()=>setStage(key);
    $("steps").append(b);
  }
}
function updateLayer(input){
  const r=input.closest(".layer"),k=r.dataset.layer;
  r.querySelector("small").textContent=input.value+"%";
  input.style.setProperty("--amt",input.value+"%");
  opacity[k]=Number(input.value)/100;
  const eye=r.querySelector(".eye");
  setButton(eye,opacity[k]>0);
  eye.innerHTML=icon(opacity[k]>0?"eye":"closed");
}
function thumbs(){
  if(!project)return;
  const [x,y,r,b]=project.obj.box;
  const scale=244/Math.max(r-x,b-y);
  const w=Math.round(scale*(r-x)),h=Math.round(scale*(b-y));
  const v=viewport(project.obj.box,w,h);
  for(const button of all("#steps button")){
    const key=button.dataset.step;
    const tile=canvas(w,h);
    project.draw(tile,v,{stage:key,image:origin});
    button.querySelector("div").replaceChildren(tile);
    if(layers.includes(key)){
      const mini=canvas(w,h);mini.getContext("2d").drawImage(tile,0,0);
      document.querySelector('.layer[data-layer="'+key+'"]>span').replaceChildren(mini);
    }
  }
}
function picker(){
  $("picker").replaceChildren();$("unpick").hidden=selection<0;
  if(!project)return;
  if(selection<0){
    const pal=element("div","palette");
    for(const item of project.byLayer.base.slice(0,14)){
      const b=element("button");b.style.background=item.data.colors[0];
      b.title="底色 Fill "+(item.id+1);b.setAttribute("aria-label",b.title);
      b.onclick=()=>{
        if(!["base","final"].includes(stage))setStage("base");
        pick(item.id);
      };
      pal.append(b);
    }
    $("picker").append(pal,element("p","","点选画面中的色块或色板，查看关联区域并改色。"));
    return;
  }
  const item=project.fills[selection],p=item.data;
  const kind={solid:"纯色",linear:"线性渐变",radial:"径向渐变"}[p.kind];
  const stops=element("div","stopbar");
  p.colors.forEach((c,j)=>{
    const chip=element("label","stop");
    chip.style.background=c.slice(0,7);
    const input=element("input");input.type="color";input.value=c.slice(0,7);
    input.setAttribute("aria-label","色标 "+(j+1));
    input.oninput=()=>{
      p.colors[j]=input.value+c.slice(7);
      chip.style.background=input.value;
      schedule();
    };
    input.onchange=()=>thumbs();
    chip.append(input);stops.append(chip);
  });
  const restore=element("button","","还原颜色");
  restore.onclick=()=>{p.colors=original[item.id].colors.slice();picker();thumbs();schedule();};
  stops.append(restore);
  $("picker").append(element("b","",names[p.layer]+" · Fill "+(item.id+1)),
    element("p","",kind+"　"+p.cells.length+" 个区域　"+item.rings.length+" 个环"),stops,
    element("p","","点击色标改色，共用这次填色的区域会同步更新。"));
}
function pick(n){selection=n;picker();schedule();}
function size(board,target,box){
  const [x,y,u,v]=box, margin=innerWidth<=620?18:38;
  const ratio=Math.min((board.clientWidth-margin)/(u-x),(board.clientHeight-margin)/(v-y));
  const w=Math.max(2,(u-x)*ratio),h=Math.max(2,(v-y)*ratio);
  const density=Math.min(2,Math.max(1,devicePixelRatio),2000/Math.max(w,h));
  target.style.width=w+"px";target.style.height=h+"px";
  const pw=Math.round(w*density),ph=Math.round(h*density);
  if(pw!==target.width||ph!==target.height){target.width=pw;target.height=ph;}
}
function schedule(){
  if(!frame)frame=requestAnimationFrame(()=>{frame=0;draw();});
}
function draw(){
  if(!project||!visible("studio"))return;
  const el=$("scene"),box=project.obj.box;
  size($("board"),el,box);
  if(center){
    const [x,y,u,v]=box;
    center=center.map((c,i)=>Math.max(box[i]+(box[i+2]-box[i])/(2*zoom),
      Math.min(c,box[i+2]-(box[i+2]-box[i])/(2*zoom))));
  }
  view=viewport(box,el.width,el.height,zoom,...(center||[]));
  project.draw(el,view,options());
  $("scale").textContent=Math.round(zoom*100)+"%";
  $("splitter").hidden=!compare;
  if(compare){
    Object.assign($("splitter").style,{width:el.style.width,height:el.style.height});
    const g=el.getContext("2d");
    const t=+$("mix").value/100;
    $("splitter").style.setProperty("--pos",100*t+"%");
    g.save();g.beginPath();g.rect(0,0,el.width*t,el.height);g.clip();
    g.setTransform(view.k,0,0,view.k,view.tx,view.ty);
    g.drawImage(origin,box[0],box[1],box[2]-box[0],box[3]-box[1]);g.restore();
  }
}
function position(e){
  const rect=$("scene").getBoundingClientRect();
  return [(e.clientX-rect.left)/rect.width,(e.clientY-rect.top)/rect.height];
}
function point([x,y]){
  return [(x*view.w-view.tx)/view.k,(y*view.h-view.ty)/view.k];
}
function magnify(ratio,at=[.5,.5]){
  if(!view)return;
  const old=zoom;
  zoom=Math.max(1,Math.min(18,old*ratio));
  center=point(at).map((c,i)=>c-(at[i]-.5)*[view.w,view.h][i]*old/(zoom*view.k));
  schedule();
}
function browse(step){
  if(!gallery.items.length)return;
  const i=indexOf(card?.id);
  openCard(gallery.items[((i<0?-1:i)+step+gallery.items.length)%gallery.items.length]);
}

let drag;
$("scene").onpointerdown=e=>{
  if(!view)return;
  $("scene").setPointerCapture(e.pointerId);
  drag={start:position(e),center:point([.5,.5]),moved:false};
};
$("scene").onpointermove=e=>{
  if(!drag)return;
  const p=position(e);
  if(Math.hypot(...drag.start.map((s,i)=>s-p[i]))<.006&&!drag.moved)return;
  drag.moved=true;
  $("scene").classList.add("moving");
  center=drag.center.map((v,i)=>v+(drag.start[i]-p[i])*[view.w,view.h][i]/view.k);
  schedule();
};
$("scene").onpointerup=e=>{
  if(drag&&!drag.moved&&["base","highlight","shadow","final"].includes(stage)){
    const xy=point(position(e));
    const hit=project.pick(...xy,stage==="final"?"base":stage);
    pick(hit?.id??-1);
  }
  drag=null;$("scene").classList.remove("moving");
};
$("scene").onpointercancel=()=>{drag=null;$("scene").classList.remove("moving");};
$("board").addEventListener("wheel",e=>{
  if(!view)return;
  e.preventDefault();magnify(Math.exp(-Math.sign(e.deltaY)*.22),position(e));
},{passive:false});
$("compare").onclick=()=>{compare=!compare;setButton($("compare"),compare);schedule();};
$("mix").oninput=schedule;
$("plus").onclick=()=>magnify(1.4);$("minus").onclick=()=>magnify(1/1.4);
$("scale").onclick=$("fit").onclick=()=>{zoom=1;center=null;schedule();};
$("focus").onclick=()=>{
  if(!card?.focus)return magnify(3/zoom);
  const [x,y,u,v]=card.focus;
  zoom=Math.max(1,Math.min(10,.9*Math.min((project.obj.box[2]-project.obj.box[0])/(u-x),(project.obj.box[3]-project.obj.box[1])/(v-y))));
  center=[(x+u)/2,(y+v)/2];schedule();
};
function fullscreen(el){
  if(document.fullscreenElement)document.exitFullscreen();
  else if(el.requestFullscreen)el.requestFullscreen().catch(()=>toast("当前浏览器不支持全屏"));
  else toast("当前浏览器不支持全屏");
}
$("full").onclick=()=>fullscreen($("work"));$("expand").onclick=()=>fullscreen(document.querySelector(".player"));
$("prev").onclick=()=>browse(-1);$("next").onclick=()=>browse(1);
$("filename").onclick=()=>location.hash="gallery";
$("unpick").onclick=()=>pick(-1);$("reset").onclick=()=>reset();
for(const id of ["gradients","feather","numbered"])$(id).onchange=schedule;
new ResizeObserver(schedule).observe($("board"));
function listCards(){
  const search=$("query").value.toLowerCase().trim(), filter=$("category").value;
  $("cards").replaceChildren();
  gallery.items.forEach((entry,i)=>{
    if(filter&&entry.title!==filter)return;
    const serial=String(i+1).padStart(2,"0");
    if(![entry.id,entry.title,entry.artist,serial].join(" ").toLowerCase().includes(search))return;
    const b=element("button","card"),im=new Image();
    im.src=url(entry.id,"thumb.webp");im.loading="lazy";
    im.alt=entry.title+" · "+serial;
    const text=element("div"),title=element("span","",entry.title);
    title.append(element("small","","#"+serial));
    const detail=element("small","stats",number(entry.stats.strokes)+" 笔");
    detail.append(element("span","",number(entry.stats.fills)+" Fill"));
    text.append(title,element("small","",entry.artist?"@"+entry.artist:entry.dimensions.join(" × ")),detail);
    b.append(im,text);b.onclick=()=>openCard(entry);
    $("cards").append(b);
  });
  if(!$("cards").childElementCount)$("cards").append(element("p","footnote","没有匹配的作品。"));
}
$("query").oninput=$("category").onchange=listCards;
function pause(){
  playing=false;
  cancelAnimationFrame(token);
  $("play").innerHTML=icon("play");$("play").setAttribute("aria-label","播放");
}
function makeReplay(autoplay){
  if(!project||!visible("replay"))return;
  pause();
  const el=$("film");
  size($("player"),el,project.obj.box);
  const v=viewport(project.obj.box,el.width,el.height);
  if(!player||v.w!==player.view.w||v.h!==player.view.h){
    player=new Replay(project,v);
    duration=Math.round(Math.min(48,Math.max(12,project.strokes.length*.052+project.fills.length*.046)));
    $("track").replaceChildren();
    for(const item of player.track){
      const b=element("button","",names[item.key]);
      b.dataset.layer=item.key;
      b.style.flexGrow=String(item.end-item.start);
      b.onclick=()=>{pause();seek(item.start);};
      $("track").append(b);
    }
  }
  if(autoplay&&fraction>=1)fraction=0;
  seek(fraction);
  if(autoplay&&!matchMedia("(prefers-reduced-motion:reduce)").matches)play();
}
function timeCode(t){
  const v=Math.floor(t*duration);
  return String(Math.floor(v/60)).padStart(2,"0")+":"+String(v%60).padStart(2,"0");
}
function seek(value){
  if(!player)return;
  fraction=Math.min(1,Math.max(0,value));
  player.draw($("film"),fraction);
  $("clock").textContent=timeCode(fraction)+" / "+timeCode(1);
  $("seek").value=String(fraction*10000);
  $("seek").style.setProperty("--amt",fraction*100+"%");
  const status=player.status(fraction);
  $("now").textContent=(names[status.layer]?names[status.layer]+" · ":"")+status.tag;
  all("#track button").forEach(b=>b.classList.toggle("active",b.dataset.layer===status.layer));
}
function play(){
  if(!player||playing)return;
  if(fraction>=1)seek(0);
  playing=true;last=performance.now();
  $("play").innerHTML=icon("pause");$("play").setAttribute("aria-label","暂停");
  function tick(now){
    if(!playing)return;
    seek(fraction+Math.max(0,now-last)*Number($("speed").value)/(1000*duration));
    last=now;
    if(fraction>=1)pause();else token=requestAnimationFrame(tick);
  }
  token=requestAnimationFrame(tick);
}
$("start").onclick=()=>{pause();seek(0);play();};
$("play").onclick=()=>playing?pause():play();
$("seek").oninput=()=>{pause();seek(+$("seek").value/10000);};
new ResizeObserver(()=>{if(player&&visible("replay"))makeReplay(playing);}).observe($("player"));
document.addEventListener("visibilitychange",()=>{if(document.hidden)pause();});
document.addEventListener("keydown",e=>{
  if(/INPUT|SELECT|BUTTON|TEXTAREA/.test(e.target.tagName)||$("formats").open)return;
  if(page==="studio"){
    if(e.key==="ArrowLeft")browse(-1);
    if(e.key==="ArrowRight")browse(1);
    if(e.key==="Escape")pick(-1);
  }
  if(page==="replay"){
    if(e.code==="Space"){e.preventDefault();$("play").click();}
    if(e.code==="ArrowLeft"||e.code==="ArrowRight"){
      e.preventDefault();pause();seek(fraction+(e.code==="ArrowLeft"?-1:1)/duration);
    }
  }
});

$("export").onclick=()=>$("formats").showModal();
$("dismiss").onclick=()=>$("formats").close();
$("formats").onclick=e=>{if(e.target===$("formats"))$("formats").close();};
for(const b of all("[data-kind]"))b.onclick=()=>{
  if(!project)return;
  $("formats").close();
  try{download(project,"Brush-"+card.id,b.dataset.kind,{...options(),selected:-1});}
  catch(e){console.error(e);toast("未能导出，请重试。");}
};
let job=null,uploadDoc=null;
const steps={
  prepare:["正在读取图片",4],lines:["提取线稿",12],centres:["匹配中心线",26],restore:["恢复笔触",42],
  graph:["建立笔画交点",56],partition:["合并相邻色区",66],fit:["拟合渐变和光影",77],
  paths:["整理闭合路径",87],ink:["计算笔画颜色",94],done:["检查矢量工程",98]
};
function uploadPanel(key){
  for(const p of ["progress","dropContent","uploadResult"])$(p).hidden=p!==key;
  $("uploadOptions").disabled=key==="progress";
}
function updateMode(){
  $("timeNote").textContent=$("mode").value==="cpu"?"通常几秒到十几秒，适合先看效果。":"JKL、VMV 和 Restore，复杂插画可能需要几分钟。";
}
$("mode").onchange=updateMode;
function again(){
  uploadPanel("dropContent");
  $("input-preview").removeAttribute("src");
  $("file").value="";
}
async function submit(file){
  if(!file||job)return;
  if(!["image/png","image/jpeg","image/webp"].includes(file.type))return toast("请选择 PNG、JPEG 或 WebP 图片");
  if(file.size>gallery.limit)return toast("图片大于 16 MB，请先缩小文件");
  const controller=new AbortController();job=controller;
  const started=performance.now();
  const mode=$("mode").value,preset=document.querySelector('[name="preset"]:checked').value;
  let current="prepare";
  const setProgress=()=>{
    const [text,n]=steps[current];
    $("percent").value=n;
    $("details").textContent=text+" · "+Math.floor((performance.now()-started)/1000)+" 秒";
  };
  $("jobName").textContent="正在生成多层矢量";
  setProgress();uploadPanel("progress");
  const ticker=setInterval(setProgress,1000);
  const blobURL=URL.createObjectURL(file);
  try{
    const res=await fetch("/api/convert?preset="+preset+"&mode="+mode,{
      method:"POST",body:file,signal:controller.signal,headers:{"Content-Type":file.type}
    });
    if(!res.ok)throw Error((await res.json()).detail||"上传失败");
    const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer="",answer=null,preview=null;
    for(;;){
      const {done,value}=await reader.read();
      if(done)break;
      buffer+=value;
      for(let newline;(newline=buffer.indexOf("\n"))>=0;){
        const msg=JSON.parse(buffer.slice(0,newline));buffer=buffer.slice(newline+1);
        if(msg.error)throw Error(msg.error);
        if(msg.step){
          current=msg.step;setProgress();
          if(current==="lines"&&!preview){
            $("input-preview").src=blobURL;
            preview=loadImage(blobURL);
          }
        }
        if(msg.project)answer=msg;
      }
    }
    if(!answer||!preview)throw Error("没有收到完整工程，请重试");
    const image=await preview;
    if(controller.signal.aborted)return;
    const source={id:"upload",title:file.name?.replace(/\.[^.]+$/,"")||"我的插画",
      dimensions:[image.naturalWidth,image.naturalHeight],stats:answer.stats};
    ++requestId;$("busy").hidden=true;
    uploadDoc={info:source,obj:answer.project,image};
    assign(source,answer.project,image);
    const out=$("output-preview"),box=answer.project.box;
    out.width=box[2]-box[0];out.height=box[3]-box[1];
    project.draw(out,viewport(box,out.width,out.height));
    $("uploadSummary").textContent=answer.stats.strokes+" 笔 · "+answer.stats.fills+" 个 Fill · "+answer.stats.aux+" 条辅助笔";
    uploadPanel("uploadResult");
    if(!visible("upload"))toast("分层完成，可在上传页查看结果。");
  }catch(e){
    if(e.name!=="AbortError")toast(e.message||"图片处理失败");
    again();
  }finally{
    URL.revokeObjectURL(blobURL);
    job=null;clearInterval(ticker);$("file").value="";
  }
}
$("uploadResult").addEventListener("click",e=>{
  if(e.target.closest("a")&&uploadDoc&&card!==uploadDoc.info)assign(uploadDoc.info,uploadDoc.obj,uploadDoc.image);
});
$("again").onclick=again;
$("cancel").onclick=()=>job?.abort();
$("file").onchange=e=>submit(e.target.files[0]);
$("browse").onclick=()=>$("file").click();
for(const n of ["dragover","dragenter","dragleave","drop"])$("drop").addEventListener(n,e=>{
  e.preventDefault();
  $("drop").classList.toggle("dragging",n==="dragover"||n==="dragenter");
  if(n==="drop")submit(e.dataTransfer.files[0]);
});
document.addEventListener("paste",e=>{if(visible("upload"))submit(e.clipboardData.files[0]);});

async function boot(){
  makeLayers();
  try{
    gallery=await fetch("/api/gallery").then(r=>r.json());
    $("count").textContent=gallery.items.length;
    $("rights").textContent=gallery.collection==="benchmark"?
      "32 张本地研究样例，原作权利归各自作者。点击创作台标题下的作者名可查看来源。":"本站示例由当前部署提供。";
    if(gallery.models)$("mode").add(new Option("完整提线 · Restore","restore"));
    updateMode();
    for(const k of new Set(gallery.items.map(c=>c.title)))$("category").add(new Option(k,k));
    $("try").hidden=!gallery.items.length;
    for(const item of gallery.items.slice(0,6)){
      const el=element("button"),im=new Image();
      im.src=url(item.id,"thumb.webp");im.alt=item.title;el.title="重新转换 "+item.title;
      el.append(im);el.onclick=async()=>{
        try{
          const blob=await fetch(url(item.id,"reference.png")).then(r=>r.blob());
          submit(new File([blob],item.title+".png",{type:"image/png"}));
        }catch{toast("样例读取失败");}
      };
      $("samples").append(el);
    }
    window.addEventListener("hashchange",show);show();
  }catch(e){console.error(e);toast("无法连接到 Brush 服务，请检查服务并刷新。");}
}
boot();
