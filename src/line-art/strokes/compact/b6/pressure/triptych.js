const images = [...document.querySelectorAll('.frame img')];
let viewX=0, viewY=0, scale=1, held=null, activeWork;
function transformViews() {
  viewX=clamp(viewX,1-scale,0);
  viewY=clamp(viewY,1-scale,0);
  for (const image of images)
    image.style.transform='translate('+100*viewX+'%,'+100*viewY+'%) scale('+scale+')';
  $('range').value=scale;
  $('factor').value=scale+'×';
}
function magnify(z,x=.5,y=.5) {
  z=clamp(Math.round(z*4)/4,1,16);
  viewX=x-(x-viewX)*z/scale;
  viewY=y-(y-viewY)*z/scale;
  scale=z;
  transformViews();
}
$('range').oninput=e=>magnify(+e.target.value);
$('resetView').onclick=()=>magnify(1);
for(const image of images) {
  const frame=image.parentElement;
  frame.onwheel=e=>{
    e.preventDefault();
    const r=frame.getBoundingClientRect();
    magnify(scale*(e.deltaY<0?1.3:1/1.3),(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height);
  };
  frame.onpointerdown=e=>{
    frame.setPointerCapture(e.pointerId);
    held={id:e.pointerId,x:e.clientX,y:e.clientY,vx:viewX,vy:viewY};
  };
  frame.onpointermove=e=>{
    if(held?.id!==e.pointerId)return;
    viewX=held.vx+(e.clientX-held.x)/frame.clientWidth;
    viewY=held.vy+(e.clientY-held.y)/frame.clientHeight;
    transformViews();
  };
  frame.onlostpointercapture=()=>held=null;
  frame.ondblclick=()=>magnify(1);
}
function refreshViews(){
  const k=$('pick').value, mode=$('mode').value, data=sources[k].comparison;
  if(activeWork!==k){magnify(1);activeWork=k;}
  const ref=$('source').value;
  [ref,'../scores',mode].forEach((key,i)=>{
    if(images[i].dataset.id!==k+key){
      images[i].src='data:image/png;base64,'+data[key].png;
      images[i].dataset.id=k+key;
    }
  });
  $('leftTitle').textContent=$('source').selectedOptions[0].textContent;
  $('variant').textContent=$('mode').selectedOptions[0].textContent;
  const a=data['../scores'].dice*100,b=data[mode].dice*100;
  $('before').textContent='Dice '+a.toFixed(2)+'%';
  $('after').textContent='Dice '+b.toFixed(2)+'%';
  $('gain').textContent='相对初次重建 '+(b>a?'+':'')+(b-a).toFixed(2)+' 个百分点';
}
for(const id of ['pick','mode','source']) $(id).addEventListener('change',refreshViews);
refreshViews();
