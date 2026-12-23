<script setup lang="ts">
import {computed} from 'vue'
import {useRouter} from 'vue-router'
import {Clock3,ArrowUpRight} from 'lucide-vue-next'
import {useCampus} from '../services/store'
import {shanghai} from '../services/places'
const props=defineProps<{now:number}>()
const s=useCampus(),router=useRouter()
const invitations=computed(()=>s.tickets.filter(t=>t.state==='offered'&&t.expires>props.now)
.map(t=>({ticket:t,event:s.events.find(e=>e.id===t.event_id&&e.phase==='live'&&e.ends>props.now)}))
.filter(x=>x.event).sort((a,b)=>a.ticket.expires-b.ticket.expires))
</script>
<template>
 <section v-if="s.role==='student'&&invitations.length" class="seat-invite">
  <div><Clock3 :size="17"/>候补邀请 · 待确认 {{invitations.length}} 场</div>
  <button v-for="{ticket,event} in invitations" :key="ticket.event_id" @click="router.push('/events?wallet=1&id='+ticket.event_id)">
   <span><b>{{event?.title}}</b><small>{{shanghai(ticket.expires)}} 前确认 · {{event?.place}}</small></span>
   <span>查看邀请 <ArrowUpRight :size="16"/></span>
  </button>
 </section>
</template>
<style scoped>
.seat-invite{background:linear-gradient(115deg,#fff6e5,#fffaf5);border:1px solid #f4d8ae;color:#703f14;border-radius:16px;padding:18px 20px;display:grid;gap:10px;margin-bottom:16px}
.seat-invite>div,.seat-invite button>span:last-child{display:flex;align-items:center;gap:6px;font-size:14px;font-weight:600}
.seat-invite button{color:inherit;text-align:left;background:none;border:none;border-top:1px solid #bf803735;display:flex;justify-content:space-between;align-items:center;gap:12px;cursor:pointer;padding:10px 0 0;font-size:16px}
.seat-invite small{display:block;margin-top:5px;font-size:13px;line-height:1.55}
.seat-invite button>span:last-child{white-space:nowrap}
.seat-invite button:hover b{text-decoration:underline}
:global(.dark) .seat-invite{background:#392d24;color:#ffdcaa;border-color:#654421}
@media(min-width:900px){
 .seat-invite{grid-template-columns:auto 1fr;align-items:center;gap:10px 26px}
 .seat-invite button{grid-column:2;border-top:none;border-left:1px solid #bf803755;padding:0 0 0 22px}
 .seat-invite button>span:first-child{display:flex;gap:22px;align-items:center;flex-wrap:wrap}
 .seat-invite small{margin:0}
}
@media(max-width:600px){.seat-invite{padding:12px 14px;margin-bottom:10px}.seat-invite button{font-size:14px}}
</style>
