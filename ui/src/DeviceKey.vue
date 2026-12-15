<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {KeyRound} from 'lucide-vue-next'
import {http} from './http'
const props=defineProps<{user?:string}>()
const emit=defineEmits<{login:[token:string]}>()
const devices=ref<any[]>([]),label=ref(''),others=ref(0)
async function refresh(){
 const data=await call('status')
 devices.value=data.devices||[];enabled.value=data.enabled;others.value=data.others||0
}
const busy=ref(false),enabled=ref(false)
const loopback=location.hostname==='127.0.0.1'&&location.protocol==='http:'
const deviceUrl='http://localhost:'+location.port+'/#/login'+(props.user?'?next=/profile':'?device=1')
const supported=window.isSecureContext && !!window.PublicKeyCredential &&
  !!(PublicKeyCredential.prototype as any).toJSON && (location.protocol==='https:'||location.hostname==='localhost')
async function call(path:string,params:Record<string,string>={}){
 return (await http.post('/api/passkeys/'+path,params)).data
}
onMounted(async()=>{if(props.user&&supported)await refresh()})
async function run(remove=false,kid="",logout=false){
 if(busy.value)return
 busy.value=true
 try{
  let password=''
  if(props.user){
   const res=await ElMessageBox.prompt(logout?'保留当前登录，退出其他会话。':remove?'解除后这把密钥无法再登录。':'仅绑定你控制的设备。已有密钥仍可使用。', '验证登录密码',{inputType:'password',inputPlaceholder:'当前密码',confirmButtonText:'继续',cancelButtonText:'取消'})
   password=res.value
   if(!password)return
   if(logout||remove){await call(logout?'others':'remove',{password,kid});await refresh();ElMessage.success(logout?'已退出其他会话':'已解除绑定');return}
  }
  const {challenge,rp}=await call(props.user?'bind':'start')
  const nonce=Uint8Array.from(atob(challenge.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0))
  const cred=props.user?await navigator.credentials.create({publicKey:{
   rp:{id:rp,name:'知行校园'},challenge:nonce,user:{id:nonce,name:props.user,displayName:props.user},
   pubKeyCredParams:[{type:'public-key',alg:-7},{type:'public-key',alg:-257}],
   authenticatorSelection:{residentKey:'required',userVerification:'required'},timeout:60000,attestation:'none'
  }}):await navigator.credentials.get({publicKey:{challenge:nonce,rpId:rp,userVerification:'required',timeout:60000}})
  if(!cred)return
  const data=await call(props.user?'finish':'assertion',{credential:JSON.stringify(cred),password,challenge,label:label.value.trim()||'我的设备'})
  if(props.user){await refresh();label.value='';ElMessage.success('通行密钥已绑定')}
  else emit('login',data.token)
 }catch(e){
  if(e instanceof DOMException)ElMessage.info('未完成设备验证，仍可使用密码登录')
 }finally{busy.value=false}
}
</script>
<template>
 <section v-if="supported && user" class="panel">
  <h2>设备免密登录</h2>
  <p>{{enabled?'已绑定，可使用设备解锁登录。':'首次绑定需验证密码。以后用设备面容、指纹或 PIN 登录，无需输入校园账号和密码。改密后需重新绑定。'}}</p>
  <div class="device-row" v-for="d in devices" :key="d.kid">
    <div><strong>{{d.label}}</strong><small v-if="d.created_at">绑定于 {{new Date(d.created_at*1000).toLocaleDateString()}} · {{d.last_used?'最近使用 '+new Date(d.last_used*1000).toLocaleString():'尚未使用'}}</small></div>
    <el-button link type="danger" :disabled="busy" @click="run(true,d.kid)">解除绑定</el-button>
  </div>
  <el-input v-model="label" maxlength="48" placeholder="设备名称，例如我的笔记本"/>
  <el-button style="margin-top:12px" :loading="busy" @click="run()">{{enabled?'添加通行密钥':'绑定通行密钥'}}</el-button>
  <el-button v-if="others" link :disabled="busy" @click="run(false,'',true)">退出其他 {{others}} 个会话</el-button>
 </section>
 <section v-else-if="user" class="panel">
 <h2>设备免密登录</h2>
 <template v-if="loopback"><p>请在 localhost 登录一次并绑定通行密钥。以后从该地址使用设备面容、指纹或 PIN 登录。两个地址的本机偏好分开保存。</p>
 <a :href="deviceUrl">前往免密设置 →</a></template>
 <p v-else>当前浏览器或站点不支持通行密钥，请使用支持此功能的浏览器及 HTTPS 站点。</p>
 </section>
 <a v-else-if="loopback" :href="deviceUrl" class="key-link"><KeyRound :size="17"/> 面容、指纹或 PIN 免密登录 ↗</a>
 <div v-else-if="supported" class="unlock"><el-button class="wide" size="large" :loading="busy" native-type="button" @click="run()"><KeyRound :size="16"/>　通行密钥登录</el-button><small>设备面容、指纹或 PIN · 首次请在个人中心绑定</small></div>
</template>

<style scoped>
.device-row{display:flex;align-items:center;justify-content:space-between;padding:14px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}.device-row small{display:block;color:var(--muted);margin-top:5px}
.unlock small{display:block;text-align:center;margin:7px 0 2px;color:var(--muted);font-size:12px;line-height:1.5}.key-link{display:flex;align-items:center;justify-content:center;gap:7px;font-size:14px;min-height:40px;color:var(--el-color-primary);text-decoration:none;border:1px solid var(--line);border-radius:10px}
</style>
