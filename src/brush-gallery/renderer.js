    function path(origin, g) {
      const base = 26;
      if (!/^-?\d+,-?\d+$/.test(origin)) throw Error("起点格式为 x,y");
      const a = [origin.split(",").map((x) => Number(x) / 4)];
      const part = /_|[1-9]?[A-Za-z]/y;
      function read() {
        const m = part.exec(g);
        if (!m) throw Error("位移分量不完整");
        const v = m[0],
          c = v.at(-1);
        if (c === "_") return 0;
        const n = c.toLowerCase().charCodeAt(0) - 96;
        if (n > base) throw Error("超出字母范围");
        return (
          (n + (v.length === 2 ? base * Number(v[0]) : 0)) *
          (c === c.toLowerCase() ? 1 : -1)
        );
      }
      while (part.lastIndex < g.length) {
        const [x, y] = a.at(-1),
          dx = read(),
          dy = read();
        if (!dx && !dy) throw Error("重复点");
        a.push([x + dx / 4, y + dy / 4]);
      }
      return a;
    }
    function spline(a, widths=null, detail=1) {
      if (a.length === 1) return [[...a[0], widths ? widths[0] : 0]];
      const h = a.slice(1).map((v, i) => dist(v, a[i])),
        n = a.length;
      // Solve the natural spline's tridiagonal system for each axis.
      const second = [0, 1].map((k) => {
        let m = Array(n).fill(0),
          c = [0];
        for (let i = 1; i < n - 1; i++) {
          const l = h[i - 1],
            r = h[i],
            den = 2 * (l + r) - l * c[i - 1];
          c[i] = r / den;
          m[i] =
            (6 * ((a[i + 1][k] - a[i][k]) / r - (a[i][k] - a[i - 1][k]) / l) -
              l * m[i - 1]) /
            den;
        }
        for (let i = n - 2; i > 0; i--) m[i] -= c[i] * m[i + 1];
        return m;
      });
      let p = [[...a[0], widths ? widths[0] : 0]],
        length = 0;
      for (let i = 0; i < n - 1; i++) {
        const steps = detail * (widths ? Math.max(2,Math.ceil(h[i]/1.5)) : Math.max(3, Math.ceil(h[i] / 0.7)));
        for (let j = 1; j <= steps; j++) {
          const t = j / steps,
            u = 1 - t;
          const q = second.map(
            (m, k) =>
              u * a[i][k] +
              t * a[i + 1][k] +
              (h[i] ** 2 / 6) * ((u ** 3 - u) * m[i] + (t ** 3 - t) * m[i + 1]),
          );
          length += dist(q, p.at(-1));
          p.push([...q, widths ? u*widths[i]+t*widths[i+1] : length]);
        }
      }
      if(!widths) for (const q of p) q[2] = (q[2] / length) * 100;
      return p;
    }
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
    function widthFn(a) {
      if (a.length === 1) return () => a[0][1];
      const h = a.slice(1).map((v, i) => v[0] - a[i][0]),
        d = h.map((v, i) => (a[i + 1][1] - a[i][1]) / v);
      function edge(l, r, x, y) {
        if (r === undefined) return x;
        const t = ((2 * l + r) * x - l * y) / (l + r);
        return x * t <= 0 ? 0 : Math.abs(t) > 3 * Math.abs(x) ? 3 * x : t;
      }
      const m = a.map((v, i) => {
        if (!i) return edge(h[0], h[1], d[0], d[1]);
        if (i === d.length) return edge(h.at(-1), h.at(-2), d.at(-1), d.at(-2));
        const b = 2 * h[i] + h[i - 1],
          c = h[i] + 2 * h[i - 1];
        return d[i - 1] * d[i] <= 0 ? 0 : (b + c) / (b / d[i - 1] + c / d[i]);
      });
      return (x) => {
        let i = 0;
        while (i < d.length - 1 && x > a[i + 1][0]) i++;
        const t = (x - a[i][0]) / h[i],
          u = 1 - t;
        return (
          (1 + 2 * t) * u * u * a[i][1] +
          (1 + 2 * u) * t * t * a[i + 1][1] +
          h[i] * t * u * (u * m[i] - t * m[i + 1])
        );
      };
    }

// B6A stores widths in 1/32 px, B2 in 1/16 px. Work in radii from here.
function pressure(s){
  const values=[];
  for(let i=0;i<s.length;i++){
    const offset=s[i]==='Z'?200:s[i]==='Y'?100:0;
    if(offset)i++;
    const rank='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWX'.indexOf(s[i])+1;
    if(!rank)throw Error('Invalid width');
    values.push((offset+rank*2));
  }
  const knots=[[0,values[0]/64]];
  for(let i=1;i<values.length-1;i+=2)knots.push([values[i],values[i+1]/64]);
  if(values.length>1)knots.push([100,values.at(-1)/64]);
  return widthFn(knots);
}

function decodeLayer(kind,text){
  const dense=kind==='B2';
  return text.replace(/\n$/, '').split('\n').slice(2).map(line=>{
    const [w,o,g='']=line.split('\t');
    const radii=dense?w.split(' ').map(v=>Number(v)/32):null;
    const width=dense?null:pressure(w);
    const points=dense?o.split(' ').map(pair=>{
      const comma=pair.indexOf(',');
      return [+pair.slice(0,comma)/8,+pair.slice(comma+1)/8];
    }):path(o,g);
    if(dense&&points.length!==radii.length)throw Error('B2 width count');
    let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
    for(const [a,b] of points){
      left=Math.min(left,a);top=Math.min(top,b);
      right=Math.max(right,a);bottom=Math.max(bottom,b);
    }
    return {points,radii,width,left,top,right,bottom};
  });
}

// Offset both sides of the centerline, using round caps. Chunk long
// strokes so that paths outside the current viewport do not reach Skia.
function sweep(stroke,detail){
  const p=spline(stroke.points,stroke.radii,detail);
  if(stroke.width)for(const q of p)q[2]=stroke.width(q[2]);
  const chunks=[];
  for(let first=0;first<Math.max(1,p.length-1);first+=192){
    const last=Math.min(first+192,p.length-1);
    const shape=new Path2D();
    let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
    const side=[];
    let angle=0,initial=0;
    for(let i=first;i<=last;i++){
      const [a,b,r]=p[i];
      left=Math.min(left,a-r);top=Math.min(top,b-r);
      right=Math.max(right,a+r);bottom=Math.max(bottom,b+r);
      const prev=p[i-1]||p[i],next=p[i+1]||p[i];
      const dx=next[0]-prev[0],dy=next[1]-prev[1];
      const length=Math.sqrt(dx*dx+dy*dy);
      if(i===first||i===last)angle=Math.atan2(dy,dx);
      if(i===first)initial=angle;
      const nx=length?dy*r/length:0,ny=length?-dx*r/length:-r;
      if(i===first)shape.moveTo(a+nx,b+ny);
      else shape.lineTo(a+nx,b+ny);
      side.push(a-nx,b-ny);
    }
    const half=Math.PI/2;
    shape.arc(...p[last],angle-half,angle+half);
    for(let j=side.length-4;j>=0;j-=2)shape.lineTo(side[j],side[j+1]);
    shape.arc(...p[first],initial+half,initial+3*half);
    shape.closePath();
    chunks.push({shape,left,top,right,bottom});
  }
  return chunks;
}

// Only the viewport consumes pixels. Rebuild geometry at finer levels
// when magnified, and reuse the paths across pans at the same level.
const MAX_ZOOM=65536;
const buffer=document.createElement("canvas");
let layers={},pending=0,focusKind='';
function loadLayer(kind,text){
  layers[kind]=decodeLayer(kind,text);
  requestPaint();
}
function resizeCards(){
  $('cards').classList.toggle('focus',!!focusKind);
  for(const b of document.querySelectorAll('.enlarge')){
    const large=b.dataset.kind===focusKind;
    b.closest('article').classList.toggle('large',large);
    b.setAttribute('aria-pressed',large);
    b.lastChild.textContent=(b.dataset.label||(b.dataset.kind==='B2'?'密集笔画':'保峰谷重绘'))+(large?' · 返回对照':' ⤢');
  }
  requestPaint();
}
function requestPaint(){
  if(!pending)pending=requestAnimationFrame(()=>{
    pending=0;
    for(const canvas of document.querySelectorAll('.frame canvas')){
      const strokes=layers[canvas.dataset.kind];
      const pixels=Math.round(canvas.getBoundingClientRect().width*devicePixelRatio);
      if(!strokes||!pixels)continue;
      const side=Math.min(4096,Math.max(pixels,Math.min(1440,pixels*3)));
      if(canvas.width!==pixels)canvas.width=canvas.height=pixels;
      if(buffer.width!==side)buffer.width=buffer.height=side;
      const ctx=buffer.getContext('2d',{alpha:false,willReadFrequently:true});
      ctx.resetTransform();ctx.fillStyle='white';ctx.fillRect(0,0,side,side);
      const scale=side*zoom/960;
      ctx.setTransform(scale,0,0,scale,x*side,y*side);
      ctx.fillStyle='black';
      const detail=2**Math.min(6,Math.max(0,Math.ceil(Math.log2(scale/3)/2)));
      const l=-960*x/zoom,t=-960*y/zoom,r=l+960/zoom,b=t+960/zoom;
      for(const stroke of strokes){
        const pad=stroke.radii?6:40;
        if(stroke.left>r+pad||stroke.right<l-pad||stroke.top>b+pad||stroke.bottom<t-pad)continue;
        if(stroke.detail!==detail){
          stroke.chunks=sweep(stroke,detail);
          stroke.detail=detail;
        }
        for(const chunk of stroke.chunks){
          if(chunk.left<=r&&chunk.right>=l&&chunk.top<=b&&chunk.bottom>=t)ctx.fill(chunk.shape);
        }
      }
      const screen=canvas.getContext('2d',{alpha:false});
      screen.imageSmoothingQuality='high';
      screen.drawImage(buffer,0,0,pixels,pixels);
      canvas.nextElementSibling.hidden=true;
      canvas.dataset.painted=String(zoom);
    }
  });
}
new ResizeObserver(requestPaint).observe($('cards'));
window.addEventListener('resize',requestPaint);
