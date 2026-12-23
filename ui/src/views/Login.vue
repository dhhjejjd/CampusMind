<script setup lang="ts">
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  Reading,
  ArrowRight,
  Monitor,
  Lock,
  User,
  Location,
} from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { form, http } from '../services/http'
import { useCampus } from '../services/store'
import DeviceKey from '../components/DeviceKey.vue'
import FaceLogin from '../components/FaceLogin.vue'
import { ScanFace } from 'lucide-vue-next'
import { campusLabel } from '../services/campusProfile'

const s = useCampus(),
  router = useRouter(),
  route = useRoute(),
  mode = ref('login'),
  loginId = ref(''),
  pass = ref(''),
  newId = ref(''),
  newPass = ref(''),
  invite = ref(''),
  useInvite = ref(false),
  recoverId = ref(''),
  proof = ref(''),
  kind = ref('recovery'),
  replacement = ref(''),
  busy = ref(false),
  deviceOnly=ref(new URLSearchParams(location.hash.split('?')[1]).get('device')==='1'),
  recovery = ref('')
const link=window.__zxEntry
if(link&&Array.isArray(link)){
 delete window.__zxEntry
 if(link[0]==='invite'){mode.value='register';newId.value=link[1];invite.value=link[2];useInvite.value=true}
 else if(link[0]==='reset'){mode.value='recover';recoverId.value=link[1];kind.value='reset';proof.value=link[2]}
}
function setKind(item: string) {
  kind.value = item
  proof.value = ''
}
function switchTo(next: string) {
  if (busy.value) return
  pass.value =
    newPass.value =
    invite.value =
    proof.value =
    replacement.value =
      ''
  useInvite.value = false
  if (next === 'recover') recoverId.value = loginId.value
  deviceOnly.value=false
  mode.value = next
}
async function enter(t: string) {
  await s.login(t)
  const target = String(route.query.next || '/home')
  router.replace(
    target.startsWith('/') && !target.startsWith('//') ? target : '/home',
  )
}
async function submit() {
  if (busy.value || mode.value === 'face' || deviceOnly.value) return
  busy.value = true
  try {
    if (mode.value === 'recover') {
      const { data } = await http.post(
        '/api/auth/recover',
        form({
          user: recoverId.value.trim(),
          password: replacement.value,
          [kind.value]: proof.value.trim(),
        }),
      )
      recovery.value = data.recovery
      loginId.value = recoverId.value.trim()
      replacement.value = proof.value = pass.value = ''
      mode.value = 'login'
      ElMessage.success('密码已更新，原恢复码已失效')
    } else if (mode.value === 'register') {
      const { data } = await http.post(
        '/api/auth/register',
        form({
          user: newId.value,
          password: newPass.value,
          ...(useInvite.value ? { invite: invite.value.trim() } : {}),
        }),
      )
      recovery.value = data.recovery
      loginId.value = newId.value
      invite.value = newId.value = ''
      useInvite.value = false
      pass.value = ''
      newPass.value = ''
      mode.value = 'login'
      ElMessage.success('注册完成，请登录')
    } else {
      const { data } = await http.post(
        '/api/auth/login',
        form({ user: loginId.value, password: pass.value }),
      )
      await enter(data.token)
    }
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="authpage">
    <section class="authphoto">
      <div class="photobrand">
        <i class="brandmark"><img src="/assets/shore-mark.svg" width="38" alt=""/></i> ZHIXING CAMPUS
      </div>
      <div class="photofoot"><strong>知行校园</strong>
        <el-icon><Location /></el-icon> {{ campusLabel() }}
      </div>
    </section>
    <section class="authside">
      <a class="screenlink" href="#/screen"
        ><el-icon><Monitor /></el-icon> 访客大屏
        <el-icon><ArrowRight /></el-icon
      ></a>
      <div class="authform">
        <h1>
          {{
            mode==='face' ? '刷脸登录' : deviceOnly ? '设备登录' : mode === 'login'
              ? '登录校园工作台'
              : mode === 'recover'
                ? '找回密码'
                : '注册学生账号'
          }}
        </h1>
        <div v-if="mode !== 'recover' && !deviceOnly" class="switcher">
          <button
            :class="{ active: mode === 'login' }"
            @click="switchTo('login')"
          >
            账号登录</button
          ><button class="face-entry" type="button" :class="{active:mode==='face'}" :aria-pressed="mode==='face'" @click="switchTo('face')">
            <ScanFace :size="17"/>刷脸登录</button
          ><button
            :class="{ active: mode === 'register' }"
            @click="switchTo('register')"
          >
            学生注册
          </button>
        </div>
        <FaceLogin v-if="mode==='face'" @login="enter" @password="switchTo('login')"/>
        <div v-else-if="deviceOnly" class="device-login">
          <DeviceKey @login="enter"/>
          <button class="key-mode" type="button" @click="switchTo('login')">返回账号登录</button>
        </div>
        <form v-else-if="mode === 'login'" @submit.prevent="submit">
          <label
            >账号<el-input
              v-model="loginId"
              :prefix-icon="User"
              size="large"
              required
              autocomplete="username"
              placeholder="输入校园账号" /></label
          ><label
            >密码<el-input
              v-model="pass"
              :prefix-icon="Lock"
              type="password"
              show-password
              size="large"
              required
              autocomplete="current-password"
              placeholder="输入密码" /></label
          ><el-button
            type="primary"
            class="wide"
            size="large"
            native-type="submit"
            :loading="busy"
            >登录 <el-icon><ArrowRight /></el-icon></el-button
          >
          <div class="login-options">
          <el-button link type="primary" @click="switchTo('recover')"
            >忘记密码？</el-button
          >
          <button class="key-mode" type="button" @click="deviceOnly=true;pass=''">使用设备解锁登录</button>
          </div>
        </form>
        <form v-else-if="mode === 'register'" @submit.prevent="submit">
          <label
            >新账号<el-input
              v-model="newId"
              required
              minlength="2"
              pattern="[a-zA-Z0-9_\-]{2,32}"
              placeholder="2–32 位字母、数字、下划线或短横线"
              maxlength="32"
              autocomplete="username" /></label
          ><label
            >设置密码<el-input
              v-model="newPass"
              type="password"
              show-password
              required
              minlength="12"
              autocomplete="new-password"
              placeholder="至少 12 位" /></label
          ><el-checkbox v-model="useInvite">我有邀请码</el-checkbox>
          <label v-if="useInvite"
            >邀请码<el-input
              v-model="invite"
              required
              autocomplete="off" /></label
          ><el-button
            native-type="submit"
            class="wide"
            type="primary"
            :loading="busy"
            >创建账号</el-button
          >
        </form>
        <form v-else @submit.prevent="submit">
          <label
            >账号<el-input
              v-model="recoverId"
              required
              autocomplete="username"
              placeholder="待找回的校园账号"
          /></label>
          <div class="switcher">
            <button
              type="button"
              v-for="item in ['recovery', 'reset']"
              :key="item"
              :class="{ active: kind === item }"
              :aria-pressed="kind === item"
              @click="setKind(item)"
            >
              {{ item === 'reset' ? '临时重置码' : '注册恢复码' }}
            </button>
          </div>
          <label
            >{{ kind === 'reset' ? '校方发放的临时重置码' : '上次保存的恢复码'
            }}<el-input
              type="password"
              v-model="proof"
              required
              autocomplete="off"
              placeholder="输入本人持有的凭证"
          /></label>
          <label
            >新密码<el-input
              v-model="replacement"
              type="password"
              show-password
              required
              minlength="12"
              maxlength="128"
              autocomplete="new-password"
              placeholder="设置 12–128 位新密码"
          /></label>
          <p>重置后原会话会退出。没有可用凭证时，请联系校方管理员。</p>
          <el-button
            native-type="submit"
            type="primary"
            class="wide"
            :loading="busy"
            >重置密码</el-button
          >
          <el-button link @click="switchTo('login')">返回登录</el-button>
        </form>
        <el-dialog
          :model-value="!!recovery"
          title="保存账号恢复码"
          width="min(420px,94vw)"
          :close-on-click-modal="false"
          :close-on-press-escape="false"
          :show-close="false"
          destroy-on-close
        >
          <p>
            忘记密码时可用它找回账号。只显示这一次，请保存在私人密码管理器中，勿发给他人。
          </p>
          <code
            style="display: block; overflow-wrap: anywhere; user-select: all"
            >{{ recovery }}</code
          >
          <template #footer
            ><el-button type="primary" @click="recovery = ''"
              >已保存，返回登录</el-button
            ></template
          >
        </el-dialog>
      </div>
    </section>
  </div>
</template>
<style scoped>
.authform .switcher button{font-size:14px;min-height:44px;white-space:nowrap;padding:5px 2px;display:flex;align-items:center;justify-content:center;gap:4px}
.authform .switcher .face-entry{flex:1.14;color:var(--el-color-primary)}
.authform .switcher button:focus-visible,.key-mode:focus-visible{outline:2px solid currentColor}
.login-options{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:4px}
.authform .login-options :is(.key-mode,.el-button.is-link){display:inline-flex;align-items:center;justify-content:center;min-height:44px;margin:0;padding:0;background:transparent;color:var(--el-color-primary);border:0;cursor:pointer;font:inherit;font-size:14px}
.login-options button:hover{text-decoration:underline}
.screenlink{display:inline-flex;align-items:center;min-height:44px}
.device-login{display:grid;gap:12px}
@media(max-width:365px){.authform .switcher button{font-size:13px}.face-entry svg{display:none}}
</style>
