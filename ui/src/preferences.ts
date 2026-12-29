import {reactive} from 'vue'
import {themes} from './places'
import {http,form} from './http'
import {ElMessage,ElMessageBox} from 'element-plus'
const users=new Map<string,{interest:string;gap:number;paused:boolean;quiet:boolean}>()
export function preferences(uid:string){
 let row=users.get(uid)
 if(row)return row
 const value=localStorage.getItem('zx:interest:'+uid)||''
 const gap=Number(localStorage.getItem('zx:gap:'+uid)??15)
 row=reactive({interest:themes.includes(value)?value:'',gap:[0,15,30,60].includes(gap)?gap:15,paused:localStorage.getItem('zx:paused:'+uid)==='1',quiet:localStorage.getItem('zx:quiet:'+uid)==='1'})
 users.set(uid,row)
 return row
}
function local(uid:string){
 const p=preferences(uid)
 for(const key of ['interest','gap','paused','quiet'] as const){
 const v=p[key]
 const k='zx:'+key+':'+uid
 if(v===''||v===false)localStorage.removeItem(k)
 else localStorage.setItem(k,v===true?'1':String(v))
 }
}

type State={enabled:boolean;busy:boolean;pending:boolean;revision:number;message:string}
const states=new Map<string,State>()
export function syncState(uid:string){
 let st=states.get(uid)
 if(!st){
  const saved=localStorage.getItem('zx:sync:'+uid)
  st=reactive({enabled:saved!==null,busy:false,pending:!!saved?.startsWith('!'),revision:Number(saved?.replace('!','')||0),message:''})
  states.set(uid,st)
 }
 return st
}
function mark(uid:string,pending:boolean){
 const st=syncState(uid)
 st.pending=pending
 localStorage.setItem('zx:sync:'+uid,(pending?'!':'')+st.revision)
}
export function stopSync(uid:string){
 const st=syncState(uid)
 if(st.busy)return
 localStorage.removeItem('zx:sync:'+uid)
 st.pending=false;st.message=''
 st.enabled=false
}
export async function pull(uid:string,manual=false){
 const st=syncState(uid)
 if(st.busy||(!manual&&(!st.enabled||st.pending)))return
 st.busy=true
 try{
  const {data}=await http.get('/compat/preference',{params:{account:uid}})
  if(!Number.isInteger(data.revision)||(!manual&&st.pending))return
  if(manual&&!await ElMessageBox.confirm(data.revision?'用账号中的兴趣、间隔、暂停和免打扰设置覆盖本机，并开启同步？':'将本机兴趣、间隔、暂停和免打扰设置保存到账户，并开启同步？','行程偏好同步').catch(()=>false))return
  st.revision=data.revision
  st.enabled=true
  if(!data.revision){mark(uid,true);st.busy=false;return await push(uid)}
  Object.assign(preferences(uid),{interest:data.interest,gap:Number(data.gap_min),paused:!!Number(data.paused),quiet:!!Number(data.quiet)})
  local(uid);mark(uid,false);st.message='已同步'
 }catch{st.message='读取失败，已保留本机设置'}
 finally{st.busy=false}
}
export function persist(uid:string){
 local(uid)
 const st=syncState(uid)
 if(!st.enabled)return
 mark(uid,true)
 if(!st.busy)void push(uid)
 else st.message='本机有修改，请重试保存'
}
export async function push(uid:string){
 const st=syncState(uid)
 if(st.busy||!st.enabled)return
 st.busy=true
 const payload=()=>{const p=preferences(uid);return {account:uid,interest:p.interest,gap_min:p.gap,paused:+p.paused,quiet:+p.quiet}}
 try{
  do{
   const before=payload()
   const {data}=await http.post('/compat/preference',form({...before,revision:st.revision}))
   if(data.revision!==st.revision+1)throw Error()
   st.revision=data.revision
   mark(uid,JSON.stringify(before)!==JSON.stringify(payload()))
  }while(st.pending)
  st.message='已同步'
 }catch{
  st.message='仅保存于本机，请重试或重新读取账号设置'
  ElMessage.warning(st.message)
 }finally{st.busy=false}
}
