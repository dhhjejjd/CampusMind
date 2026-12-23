import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { http, setToken, token } from './http'
import { displayVenue, isBlindReview } from './campusProfile'
import { isOnline, readEdgeSnapshot, saveEdgeSnapshot } from './edgeRoute'
export type EventRow = {
  peer_topic?:string
  sample_intro?:string
  public_catalog?:number
  id: number
  owner?: string
  deadline:number
  gate_user?:string
  revision: number
  can_checkin?: boolean
  entrance?: string
  gate_start?: number
  gate_stop?: number
  registration_state?: string
  floor_no?: number
  room_name?: string
  title: string
  place: string
  phase: string
  starts: number
  ends: number
  offered?: number
  register_at?: number
  booked: number
  arrived: number
  waiting: number
  capacity: number
}
export type Venue = { id: string; name: string; seats?:number; availability?:string }
export const roleNames: Record<string, string> = {
  student: '学生',
  club: '社团负责人',
  gate: '签到员',
  admin: '校方管理',
  system: '系统运维',
  auditor: '审计员',
}
export const useCampus = defineStore('campus', () => {
  const user = ref(''),
    name = ref(''),
    avatar=ref(''),cardVersion=ref(-1),
    role = ref(''),
    events = ref<EventRow[]>([]),
    venues = ref<Venue[]>([]),
    reviews=ref<Record<number,string>>({}),
    moves=ref<any[]>([]),moveReceipts=ref<any[]>([]),changes=ref<any[]>([]), updated=ref(0),
    notices = ref<any[]>([]),
    tickets = ref<any[]>([]),
    grants = ref<any[]>([]),
    busy = ref(false)
  let initial: Promise<void> | undefined,
    epoch = 0
  function clear() {
    if(user.value)sessionStorage.removeItem('zx:review:'+user.value+':'+role.value)
    epoch++
    user.value = name.value = role.value = avatar.value = ''
    cardVersion.value=-1
    events.value = []
    venues.value = []
    reviews.value={}
    moves.value=[];moveReceipts.value=[];changes.value=[];updated.value=0
    notices.value = []
    tickets.value = []
    grants.value = []
    initial = undefined
    setToken('')
    sessionStorage.removeItem('zx:activity-filter')
    sessionStorage.removeItem('zx:private-calendar:v1')
    sessionStorage.removeItem('zx-grant')
    sessionStorage.removeItem('zx-work-focus')
  }
  async function hydrate() {
    if (!token()) return
    const generation = epoch
    const { data } = await http.get('/api/auth/me')
    if (generation !== epoch) return
    user.value = data.user
    name.value = data.profile?.display_name || data.user
    role.value = data.role
    grants.value = data.grants || []
    if (!sessionStorage.getItem('zx-grant')) void refreshCard().catch(()=>{})
  }
  function updateCard(data:any,generation:number){
    if(generation!==epoch||data.account!==user.value||data.revision<cardVersion.value)return
    name.value=data.name
    avatar.value=data.avatar?'data:image/jpeg;base64,'+data.avatar:''
    cardVersion.value=data.revision
  }
  async function refreshCard(){
    const generation=epoch
    if(!user.value||sessionStorage.getItem('zx-grant'))return
    const {data}=await http.get('/api/auth/card',{params:{account:user.value}})
    updateCard(data,generation)
  }
  async function saveCard(display:string,revision:number,picture:string,avatar:string){
    const generation=epoch
    const {data}=await http.post('/api/auth/profile',new URLSearchParams({account:user.value,display,revision:String(revision),picture,avatar}))
    updateCard(data,generation)
  }
  async function init() {
    if (!initial)
      initial = hydrate().catch((e) => {
        initial = undefined
        throw e
      })
    await initial
  }
  let request=0
  const synced=ref(0)
  async function load(quiet=false) {
    if (!user.value) return
    const gen = epoch
    const attempt=++request
    if(!quiet)busy.value = true
    try {
      if (!isOnline()) {
        const snapshot = readEdgeSnapshot(user.value)
        if (snapshot) {
          events.value = snapshot.events as EventRow[]
          tickets.value = snapshot.tickets as any[]
          reviews.value = Object.fromEntries((snapshot.notes as any[]).map(n => [n.event_id, n.body]))
        }
        return
      }
      const [s, b] = await Promise.all([
        http.get('/api/state'),
        http.get('/api/board'),
      ])
      if (gen === epoch && attempt===request) {
        synced.value=Number(s.data.updated)-performance.now()
        events.value = (s.data.events || []).filter(
          (e: EventRow & { public_catalog?: number; owner?: string }) =>
            e.can_checkin || Number(e.public_catalog) !== 0 ||
            e.owner === user.value ||
            ['admin', 'system'].includes(role.value) ||
            s.data.mine?.some(
              (ticket: { event_id: number }) => ticket.event_id === e.id,
            ),
        ).map((e: EventRow) => isBlindReview() ? { ...e, place: displayVenue(e.place) } : e)
        reviews.value=Object.fromEntries((s.data.reviewNotes||[]).map((n:any)=>[n.event_id,n.body]))
        moves.value=s.data.moveTasks||[];moveReceipts.value=s.data.moveReceipts||[];changes.value=s.data.changes||[];updated.value=Number(s.data.updated)
        notices.value = s.data.notices || []
        tickets.value = s.data.mine || []
        venues.value = (s.data.venues || b.data.venues || []).map((venue: Venue) => isBlindReview() ? { ...venue, name: displayVenue(venue.name) } : venue)
        saveEdgeSnapshot({ uid: user.value, events: events.value, tickets: tickets.value, notes: s.data.reviewNotes || [] })
      }
    } finally {
      if (gen === epoch) busy.value = false
    }
  }
  async function login(t: string) {
    clear()
    setToken(t)
    try {
      await hydrate()
      await load()
    } catch (e) {
      clear()
      throw e
    }
  }
  async function logout() {
    try {
      await http.post('/api/auth/logout')
    } finally {
      clear()
    }
  }
  return {
    catalog: computed(()=>events.value.filter(e=>Number(e.public_catalog)!==0)),
    reviews, synced,changes,updated,moves,moveReceipts,
    user,
    name,avatar,cardVersion,refreshCard,saveCard,
    role,
    events,
    venues,
    notices,
    tickets,
    grants,
    busy,
    init,
    hydrate,
    load,
    login,
    logout,
    clear,
  }
})
