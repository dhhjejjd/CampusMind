// An origin-bound signing key. Only the public part can leave this browser.
export type FaceDevice = { publicId:string, signing:CryptoKey }
function base64(b:ArrayBuffer){
 return btoa(String.fromCharCode(...new Uint8Array(b))).replace(/=/g,'').replace(/\+/g,'-').replace(/\//g,'_')
}
async function db(){
 return new Promise<IDBDatabase>((ok,no)=>{
  const req=indexedDB.open('campus-face',1)
  req.onupgradeneeded=()=>req.result.createObjectStore('browser')
  req.onsuccess=()=>ok(req.result)
  req.onerror=()=>no(req.error)
  req.onblocked=()=>no(new Error())
 })
}
async function entry(action:'read'|'write'|'remove',record?:FaceDevice){
 const database=await db()
 try{
  return await new Promise<FaceDevice|undefined>((ok,no)=>{
   const tx=database.transaction('browser',action==='read'?'readonly':'readwrite')
   const store=tx.objectStore('browser')
   const op=action==='read'?store.get('current'):action==='remove'?store.delete('current'):store.put(record,'current')
   tx.oncomplete=()=>ok(action==='read'?op.result:record)
   tx.onabort=()=>no(tx.error)
  })
 }finally{database.close()}
}
export const currentDevice=()=>entry('read')
export const removeDevice=()=>entry('remove')
export async function enrollDevice(){
 const pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},false,['sign','verify'])
 const next={signing:pair.privateKey,publicId:base64(await crypto.subtle.exportKey('spki',pair.publicKey))}
 // Persist before sending a photo so a storage failure cannot silently create a login.
 const previous=await currentDevice()
 await entry('write',next)
 return {next,undo:async()=>{
  if((await currentDevice())?.publicId===next.publicId)
   await (previous?entry('write',previous):removeDevice())
 }}
}
export async function signCapture(device:FaceDevice,challenge:string,photo:Blob){
 const header=new TextEncoder().encode('campus-face-v1/'+challenge+'/')
 const digest=await crypto.subtle.digest('SHA-256',await photo.arrayBuffer())
 const bytes=new Uint8Array(header.length+digest.byteLength)
 bytes.set(header);bytes.set(new Uint8Array(digest),header.length)
 return base64(await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},device.signing,bytes))
}
