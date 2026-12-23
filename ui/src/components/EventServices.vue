<script setup lang="ts">
import {ref,computed,onMounted,defineAsyncComponent} from 'vue'
import {useCampus,type EventRow} from '../services/store'
import {sessionHeaders} from '../services/http'
import '../assets/styles/services.css'
const props=defineProps<{event:EventRow}>()
const s=useCampus(),auth=ref<Record<string,string>>(),panel=ref('')
const host=computed(()=>s.role==='admin'||s.role==='club'&&props.event.owner===s.user)
const ForumDesk=defineAsyncComponent(()=>import('./services/ForumDesk.vue'))
const SessionRoomPanel=defineAsyncComponent(()=>import('./services/SessionRoomPanel.vue'))
const ShiftManager=defineAsyncComponent(()=>import('./services/ShiftManager.vue'))
const HelpDesk=defineAsyncComponent(()=>import('./services/HelpDesk.vue'))
const PreparationPanel=defineAsyncComponent(()=>import('./services/PreparationPanel.vue'))
const EventDeskUI=defineAsyncComponent(()=>import('./services/EventDeskUI.vue'))
onMounted(async()=>auth.value=await sessionHeaders())
</script>
<template>
<div @keydown.esc.stop v-if="auth&&['student','club','admin'].includes(s.role)" class="business event-services">
<div class="event-links">
<button v-if="s.role==='student'||s.role==='admin'" @click="panel='help'">{{s.role==='admin'?'处理反馈':'申请帮助'}}</button>
<template v-if="host">
<button @click="panel='prep'">筹备方案</button>
<button @click="panel=panel==='shift'?'':'shift'">岗位安排</button>
<button v-if="['live','ended'].includes(event.phase)" @click="panel='roster'">现场名单与复盘</button>
</template></div>
<HelpDesk v-if="panel==='help'" :event="event" :auth="auth" :staff="s.role==='admin'" @close="panel=''"/>
<PreparationPanel v-if="panel==='prep'&&host" :event="event" :auth="auth" @close="panel=''"/>
<EventDeskUI v-if="panel==='roster'&&host" :event="event" :auth="auth" :states="{booked:'已报名',in:'已签到',offered:'已邀请',waiting:'候补中'}" @close="panel=''"/>
<ShiftManager v-if="panel==='shift'&&host" :auth="auth" :event="event"/>
<ForumDesk :event="event" :auth="auth" :role="s.role"/>
<SessionRoomPanel :event="event" :auth="auth"/>
</div>
</template>