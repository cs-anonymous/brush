// BGS1: 4 byte signature, then 52 bytes per curve, little endian.
// Keep the depth as float32: near-equal values can change occlusion order.
function pack(P){
 const buf=new ArrayBuffer(4+52*P.length/28),v=new DataView(buf)
 v.setUint32(0,0x42475331)
 for(let i=0,k=4;i<P.length;i+=28,k+=52){
  for(let j=0;j<20;j++){
   const q=Math.round(P[i+j]*8192)
   if(q< -32768||q>32767)throw Error("控制点超出紧凑格式范围，请保存原精度文件")
   v.setInt16(k+j*2,q,true)
  }
  for(let j=0;j<6;j++)v.setUint8(k+40+j,Math.round(P[i+20+j]*255))
  const scale=Math.round(P[i+26]*4096)
  if(scale>65535)throw Error("笔宽超出范围，请保存原精度文件")
  v.setUint16(k+46,scale,true)
  v.setFloat32(k+48,P[i+27],true)
 }
 return buf
}
function unpack(buf){
 const v=new DataView(buf),n=(buf.byteLength-4)/52
 if(!Number.isInteger(n)||n<1||v.getUint32(0)!==0x42475331)throw Error("无效的 BGS1 文件")
 const P=new Float32Array(n*28)
 for(let i=0,k=4;i<P.length;i+=28,k+=52){
  for(let j=0;j<20;j++)P[i+j]=v.getInt16(k+j*2,true)/8192
  for(let j=0;j<6;j++)P[i+20+j]=v.getUint8(k+40+j)/255
  P[i+26]=v.getUint16(k+46,true)/4096
  P[i+27]=v.getFloat32(k+48,true)
 }
 return P
}
