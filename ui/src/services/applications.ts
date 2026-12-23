import {ref} from 'vue'
import {CalendarDays,Ticket,Heart,CalendarCheck,NotebookPen,Users,MapPin,Monitor,FileCheck2,ScanLine,BookOpen,Clock,MessagesSquare,Library,ShieldCheck,Bell,UserRound,Settings2,ClipboardList,LayoutGrid,Lightbulb,ChartColumn,CalendarPlus,PanelsTopLeft,KeyRound,House} from 'lucide-vue-next'
import type {Component} from 'vue'
export type Entry={name:string;path:string;icon:Component;group:string;hint:string;roles?:string[];own?:boolean}
const student=['student'],host=['club','admin']
export const apps:Entry[]=[
 {name:'工作台',path:'/home',icon:House,group:'导航',hint:'返回首页'},
 {name:'全部应用',path:'/apps',icon:LayoutGrid,group:'导航',hint:'校园服务与常用入口'},
 {name:'活动中心',path:'/events',icon:CalendarDays,group:'活动',hint:'发现活动、报名与现场互动'},
 {name:'我的票夹',path:'/events?wallet=1',icon:Ticket,group:'活动',hint:'报名结果、候补与电子票',roles:student},
 {name:'我的日程',path:'/events?wallet=1&calendar=1',icon:CalendarCheck,group:'活动',hint:'按月查看报名行程',roles:student},
 {name:'我的收藏',path:'/events?saved=1',icon:Heart,group:'活动',hint:'查看本机收藏的活动',roles:student},
 {name:'个人计划',path:'/schedule',icon:NotebookPen,group:'活动',hint:'安排空闲时间与候选活动',roles:student,own:true},
 {name:'岗位邀请',path:'/shifts',icon:Clock,group:'活动',hint:'确认岗位、查看值班时间',roles:student,own:true},
 {name:'校园搭子',path:'/buddies',icon:Users,group:'社区',hint:'寻找伙伴、邀请与协作',roles:student,own:true},
 {name:'校园愿望',path:'/wishes',icon:Lightbulb,group:'社区',hint:'提议、关注与活动认领',roles:['student',...host],own:true},
 {name:'校园指南',path:'/guides',icon:BookOpen,group:'社区',hint:'搜索办事流程与常见问题'},
 {name:'新建活动',path:'/events?create=1',icon:CalendarPlus,group:'组织',hint:'填写场次信息并保存草稿',roles:['club']},
 {name:'我的申请',path:'/events?tasks=1',icon:ClipboardList,group:'组织',hint:'草稿、待审与退回修改',roles:['club']},
 {name:'审批中心',path:'/events?tasks=1',icon:FileCheck2,group:'组织',hint:'待我审批的活动',roles:['admin']},
 {name:'活动筹备',path:'/planning',icon:PanelsTopLeft,group:'组织',hint:'任务画布与议题排期',roles:host},
 {name:'场馆管理',path:'/venues',icon:MapPin,group:'组织',hint:'场地调整、影响预览与回执',roles:host},
 {name:'现场核验',path:'/events?gate=1',icon:ScanLine,group:'现场',hint:'已授权的场次与入口',roles:['gate']},
 {name:'校园地图',path:'/map',icon:MapPin,group:'现场',hint:'查看建筑、路线与场馆活动'},
 {name:'实时大屏',path:'/screen',icon:ChartColumn,group:'现场',hint:'校园活动与累计签到统计'},
 {name:'我的隐私库',path:'/knowledge',icon:Library,group:'学习',hint:'知识空间、文件、笔记与检索'},
 {name:'活动助手',path:'/chat',icon:MessagesSquare,group:'学习',hint:'小知问答与待办提醒'},
 {name:'账号管理',path:'/accounts',icon:KeyRound,group:'管理',hint:'身份授权与账号状态',roles:['system'],own:true},
 {name:'运维中心',path:'/ops',icon:Monitor,group:'管理',hint:'服务状态与运行指标',roles:['system','admin']},
 {name:'权限审计',path:'/audit',icon:ShieldCheck,group:'管理',hint:'查询授权与操作记录',roles:['system','auditor']},
 {name:'消息通知',path:'/notices',icon:Bell,group:'个人',hint:'活动变更与未读提醒'},
 {name:'账号安全',path:'/security',icon:Settings2,group:'个人',hint:'密码、会话与账户设置',own:true},
 {name:'个人中心',path:'/profile',icon:UserRound,group:'个人',hint:'偏好、设备和通行密钥'}
]
export const available=(role:string)=>apps.filter(a=>(!a.roles||a.roles.includes(role))&&(!a.own||!sessionStorage.getItem('zx-grant')))
export function command(role:string,text:string){
 const wanted=text.trim().replace(/^(请|帮我|请帮我)?(打开|去|前往|进入|查看|带我去)/,'').replace(/[。！]$/,'')
 if(wanted===text.trim())return
 const aliases:Record<string,string>={'知识空间':'我的隐私库','隐私库':'我的隐私库','票夹':'我的票夹','全部业务入口':'全部应用','应用中心':'全部应用','愿望墙':'校园愿望','地图':'校园地图','我的登录设备':'个人中心','登录设备':'个人中心','待我审批':'审批中心','我的行程':'我的日程','场地调整':'场馆管理'}
 return available(role).find(a=>a.name===(aliases[wanted]||wanted))?.path
}
export const revision=ref(0)
function bucket(uid:string,role:string,kind:string){return ['zx-apps-v1',uid,role,sessionStorage.getItem('zx-grant')||'self',kind].join(':')}
export function selected(uid:string,role:string,kind='pins'){
 void revision.value
 let keys:string[]=[]
 try{keys=JSON.parse(localStorage.getItem(bucket(uid,role,kind))||'[]')}catch{}
 const list=available(role)
 return (Array.isArray(keys)?[...new Set(keys)]:[]).map(k=>list.find(a=>a.path===k)).filter((a):a is Entry=>!!a)
}
export function storeApps(uid:string,role:string,entries:Entry[],kind='pins'){
 localStorage.setItem(bucket(uid,role,kind),JSON.stringify(entries.map(a=>a.path)))
 revision.value++
}
export function remember(uid:string,role:string,path:string){
 const entry=available(role).filter(a=>a.group!=='导航'&&(a.path===path||path.startsWith(a.path+'?')||path.startsWith(a.path+'&'))).sort((a,b)=>b.path.length-a.path.length)[0]
 if(entry)storeApps(uid,role,[entry,...selected(uid,role,'recent').filter(a=>a!==entry)].slice(0,4),'recent')
}
