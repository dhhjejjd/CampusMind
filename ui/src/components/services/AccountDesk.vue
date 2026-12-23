<script>
import {ElMessage} from 'element-plus'
import CampusList from './CampusList.vue'
import WbDialog from './WorkbenchDialog.vue'
export default {
components:{WbDialog,CampusList},
 props:['request','session','grant','surface'],emits:['login','logout','switch'],
 data:()=>({mode:'login',useBackup:false,forms:Object.fromEntries(['login','register','recover'].map(k=>[k,{user:'',password:'',code:'',visible:false}])),pw:'',repeat:'',reveal:false,current:'',msg:'',users:[],logs:[],more:false,grants:[],target:'',accountOpen:false,role:'gate',scope:'',auditFilter:'',lookup:'',inviteUser:'',hours:4,me:null,label:'',personalized:true,busy:false}),
 async mounted(){const link=/^#(invite|reset)\/([A-Za-z0-9_-]{2,32})\/([A-Za-z0-9_-]{43})$/.exec(location.hash);
 if(link&&!this.session){this.mode=link[1]==='reset'?'recover':'register';this.forms[this.mode].user=link[2];this.forms[this.mode].link=link[3];history.replaceState(null,'',location.pathname);}
 if(this.surface){await this.run(this.surface==="accounts"?this.list:()=>this.audit());return}if(this.session)await this.run(()=>this.load())},
 methods:{
  async call(op,args){return (await this.request('auth/'+op,args?{method:'POST',body:new URLSearchParams(args)}:{})).json()},
  async run(fn){if(this.busy)return;this.busy=true;this.msg='';try{await fn()}catch(e){this.msg=e.message}finally{this.busy=false}},
  switchEntry(mode){if(this.busy)return;this.forms[this.mode].visible=false;this.mode=mode;this.useBackup=false;this.msg=''},
  async enter(mode){if(mode!==this.mode)return;const f=this.forms[mode],args={user:f.user,password:f.password};if(f.link)args[mode==='recover'?'reset':'invite']=f.link;else if(mode==='recover')args.recovery=f.code;
   const s=await this.call(mode,args);f.password='';f.code='';f.link='';f.visible=false;
   if(s.recovery){this.msg='请离线保存这份一次性备用码。忘记密码时可以用它找回账号：'+s.recovery;this.mode='login';return}
   this.$emit('login',s)},
  async load(){this.me=await this.call('me');this.label=this.me.profile.display_name;this.personalized=!!this.me.profile.personalized},
  async endOthers(){
   await this.call('logoutOthers',{current:this.current})
   this.clearSecret();this.msg='已退出其他设备'
  },
  async endAll(){if(confirm('全部设备都将退出，包括本次登录。确定继续？'))await this.secure('logoutAll',{})},
  async closeStudent(){if(confirm('确定永久注销账号并释放未签到席位？'))await this.secure('close',{current:this.current})},
  clearSecret(){this.current=this.pw=this.repeat=this.msg='';this.reveal=false},
  async updatePassword(){
   if(!this.current||!this.pw||!this.repeat)throw Error('请完整填写三项密码')
   if(this.pw.trim()!==this.pw)throw Error('密码首尾不能有空格')
   if(this.pw.length<12||this.pw.length>128)throw Error('新密码需要 12 至 128 个字符')
   if(this.pw===this.current)throw Error('新密码不能与当前密码相同')
   if(this.pw!==this.repeat)throw Error('两次输入的新密码不一致')
   await this.secure('password',{current:this.current,password:this.pw})
   this.clearSecret()
   ElMessage.success('密码已修改，请在各设备重新登录')
  },
  async secure(op,args){if(op==='revoke'&&!window.confirm('确认撤销这项授权？'))return;await this.call(op,args);this.msg='操作已完成';if(['logout','logoutAll','close','password'].includes(op)){this.current='';this.pw='';this.me=null;this.$emit('logout')}},
  async issueLink(op,user=this.target){const x=await this.call(op,{user});this.msg=op==='revokeLink'?'链接已撤销':location.origin+'/#'+(op==='issueInvite'?'invite':'reset')+'/'+user+'/'+x.code;},
  async audit(before){const page=await this.call('audit?action='+encodeURIComponent(this.auditFilter)+(before?'&before='+before:''));this.logs=before?this.logs.concat(page):page;this.more=page.length===100},
  async list(){this.users=await this.call('users')},
  async getGrants(){this.grants=await this.call('grants?user='+encodeURIComponent(this.target))},
  async action(op){const title={freeze:'冻结账号',unfreeze:'解除冻结',grant:'授予身份'}[op];if(title&&!window.confirm(title+' · '+this.target+'？'))return;await this.secure(op,{user:this.target,role:this.role,scope:this.scope,expires:Math.floor(Date.now()/1000)+Math.round(this.hours*3600)});await this.list();await this.getGrants()}
 },
 
}
</script>
<template>
<section class="account-pane"><div v-if="surface" class="identity-work"><template v-if="surface==='accounts'"><campus-list :rows="users" :fields="['uid']" facet="status" facet-label="账号状态" :loading="busy" hint="输入账号" v-slot="{items}"><div class="identity-list" aria-label="匹配账号"><button v-for="u in items" :key="u.uid" :aria-pressed="u.uid===target" :disabled="busy" @click="target=u.uid;msg='';grants=[];accountOpen=true;run(getGrants)"><strong>{{u.uid}}</strong><span>{{u.status==='active'?'正常':u.status==='frozen'?'已冻结':u.status}}</span></button></div></campus-list><wb-dialog title="为新账号生成注册链接"><form @submit.prevent="run(()=>issueLink('issueInvite',inviteUser))"><label>拟注册账号<input v-model.trim="inviteUser" required maxlength="32"></label><button :disabled="busy || !inviteUser">生成注册链接</button></form></wb-dialog><el-drawer v-model="accountOpen" :title="target+' · 账号管理'" size="min(520px,100vw)"><fieldset v-if="target" :disabled="busy"><legend>{{target}} · 账号操作</legend><button @click="run(()=>action('freeze'))" :disabled="!target">冻结</button><button @click="run(()=>action('unfreeze'))" :disabled="!target">解冻</button>
 <p><button @click="run(()=>issueLink('issueInvite'))">生成指定账号注册链接（24小时）</button><button @click="run(()=>issueLink('issueReset'))">生成学生重置链接（10分钟）</button><button @click="run(()=>issueLink('revokeLink'))">撤销该账号链接</button></p><p><label>授予身份<select v-model="role"><option value="gate">签到员</option><option value="club">社团负责人</option><option value="admin">校方审批员</option><option value="auditor">只读审计员</option></select></label><input v-model="scope" placeholder="场次ID或社团账号；全局留空"><label>有效小时<input type="number" v-model="hours" min="0.01" step="0.01"></label><button @click="run(()=>action('grant'))">授权</button></p><button @click="run(getGrants)">查询已有授权</button><p v-for="g in grants">{{g.role_name}} · {{g.scope_id}} <button @click="run(async()=>{await secure('revoke',{user:target,grant:g.gid});await getGrants()})">撤权</button></p></fieldset><p role="status">{{msg}}</p></el-drawer></template><template v-else><form @submit.prevent="run(()=>audit())"><label>操作筛选<input v-model="auditFilter"></label><button>查询</button></form><campus-list :rows="logs" :fields="['actor','action','request_id']" facet="result" facet-label="结果" :loading="busy" hint="操作、人员或请求编号" v-slot="{items}"><ol><li v-for="l in items" :key="l.seq"><strong>{{l.action}} · {{l.result}}</strong> {{l.actor}}<br><small>{{new Date(l.at_time*1000).toLocaleString()}} · {{l.request_id}}</small></li></ol></campus-list><button v-if="more" @click="run(()=>audit(logs.at(-1).seq))">加载更多</button></template><p role="status">{{msg}}</p></div><div v-else><template v-if="session"><select v-if="grant || me?.grants?.length" aria-label="当前工作身份" :value="grant||''" @change="$emit('switch',$event.target.value)"><option value="">原始身份</option><option v-for="g in me?.grants||[]" :value="g.gid">{{g.role_name}} · {{g.scope_id||'全局'}} · {{new Date(g.expires*1000).toLocaleString()}}</option></select>
 <div class="security-controls"><strong>{{session.user}}</strong>
 <wb-dialog title="个人资料与隐私"><label>显示名<input v-model="label" maxlength="80"></label><label><input type="checkbox" v-model="personalized">允许个性化推荐</label><button @click="run(()=>secure('profile',{display:label,personalized:personalized?1:0}))">保存设置</button>
 </wb-dialog><wb-dialog title="修改密码" @open="clearSecret" @close="clearSecret">
 <form class="password-change" @submit.prevent="run(updatePassword)">
  <p>修改后所有设备都将退出登录。请用新密码重新登录。</p>
  <input type="hidden" autocomplete="username" :value="session.user">
  <label>当前密码<input v-model="current" autocomplete="current-password" :type="reveal?'text':'password'" maxlength="128" required></label>
  <label>新密码<input v-model="pw" autocomplete="new-password" :type="reveal?'text':'password'" placeholder="12 至 128 个字符" maxlength="128" required></label>
  <label>确认新密码<input v-model="repeat" autocomplete="new-password" :type="reveal?'text':'password'" maxlength="128" required></label>
  <label><input type="checkbox" v-model="reveal">显示密码</label>
  <strong role="alert" v-if="msg">{{msg}}</strong>
  <button class="primary" :disabled="busy">{{busy?'正在修改…':'确认修改密码'}}</button>
 </form>
 </wb-dialog>
 <wb-dialog title="登录设备" @open="clearSecret" @close="clearSecret">
  <p>如果在公共设备上登录过，可以让其他设备退出，保留本次登录。</p>
  <form @submit.prevent="run(endOthers)"><label>当前密码<input v-model="current" type="password" autocomplete="current-password" required></label>
  <button :disabled="busy">退出其他设备</button></form>
  <p role="status">{{msg}}</p>
  <button :disabled="busy" @click="run(endAll)">退出全部设备</button>
 </wb-dialog>
 <wb-dialog v-if="session.role==='student'" title="注销账号" @open="clearSecret" @close="clearSecret">
  <p>注销后无法再登录，未签到的席位将释放。若只想离开当前设备，请选择退出登录。</p>
  <label>当前密码<input v-model="current" type="password" autocomplete="current-password"></label>
  <button :disabled="busy||!current" @click="run(closeStudent)">申请注销</button><p role="status">{{msg}}</p>
 </wb-dialog>
  <button @click="run(()=>secure('logout',{}))">退出登录</button><p role="status" v-if="msg">{{msg}}</p></div></template><p role="status" v-if="!session && msg">{{msg}}</p></div></section>
</template>
