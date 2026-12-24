<script setup lang="ts">
import { computed, ref, onActivated, onDeactivated, onBeforeUnmount, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Upload, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { http, download, token } from '../services/http'
import { useCampus } from '../services/store'
import Review from '../components/Review.vue'
import ImageReader from '../components/ImageReader.vue'
import { BookOpen, FolderLock } from 'lucide-vue-next'
import { roundRequestId } from '../services/rounds'
import { drainPendingNotes, isOnline, queueNote } from '../services/edgeRoute'
const note=ref(''),noteName=ref(''),noteOpen=ref(false)
function importNote(){
 const name=noteName.value.trim().replace(/[\\/:*?"<>|]/g,'_')
 if(!name||!note.value.trim())return
 if (!isOnline()) {
  const queued=queueNote({id: roundRequestId(), uid: s.user, body: note.value, baseRevision: 0})
  if(queued==='queued'||queued==='updated'){
   note.value='';noteName.value='';noteOpen.value=false
   ElMessage.info('已保存到本机待同步队列，联网后自动上传')
  }else if(queued==='full'){
   ElMessage.warning('本机待同步笔记已达 50 条，请先联网同步；当前草稿已保留')
  }else{
   ElMessage.error('本机待同步队列写入失败，当前草稿已保留，请检查浏览器存储空间')
  }
  return
 }
 start()
 const f=new File([note.value],name+'.txt',{type:'text/plain'})
 batch.value=[f];file.value=f;noteOpen.value=false;next()
}
async function previous(row:any,n:string){
 const r=await http.post('/api/knowledge/'+row.scope+'/'+row.id+'/edit',{action:'history',version:row.version,previous:Number(n)},{responseType:'blob'})
 const ext=r.headers['content-disposition']?.match(/\.([a-z0-9]+)"?$/)?.[1]||'bin'
 download(r.data,row.name.replace(/\.[^.]+$/,'')+'-v'+n+'.'+ext)
}
const s = useCampus(),
  route = useRoute(),
  router = useRouter(),
  rows = ref<any[]>([]),
  tab=ref('all'), folder=ref(''), grid=ref(true),
  scope = ref(''),
  q = ref(''),
  status = ref(''),
  page = ref(1),
  loading = ref(true),
  failed = ref(false),
  drawer = ref(false),
  step = ref(0),
  target = ref<any>(),
  batch=ref<File[]>([]),
  file = ref<File>(),
  dest = ref('personal'),
  busy = ref(false),
  detail = ref<any>(),
  detailOpen = ref(false)
type Section='personal'|'demo'|'all'
const section=ref<Section>('personal'),missing=ref(false)
const isExample=(domain:string)=>domain==='demo'
const sectionFor=(domain:string)=>isExample(domain)?'demo':'personal'
const domainLabel=(domain:string)=>domain==='personal'?'个人资料':isExample(domain)?'示例资料':domain
const sections=computed(()=>[
  {key:'personal' as const,name:'个人资料',icon:FolderLock,count:rows.value.filter(r=>!isExample(r.scope)&&r.state!=='trash').length},
  {key:'demo' as const,name:'示例资料',icon:BookOpen,count:rows.value.filter(r=>isExample(r.scope)&&r.state!=='trash').length},
])
const sectionName=computed(()=>sections.value.find(x=>x.key===section.value)?.name||'全部分区')
const localRows=computed(()=>section.value==='all'?rows.value:rows.value.filter(r=>sectionFor(r.scope)===section.value))
const domains=computed(()=>[...new Set<string>(localRows.value.map(x=>x.scope))])
const hasFilters=computed(()=>!!(q.value||folder.value||scope.value||status.value))
const emptyText=computed(()=>{
  if(hasFilters.value)return '当前筛选条件下没有匹配的资料'
  if(tab.value==='trash')return sectionName.value+'的回收站为空'
  if(tab.value==='stars')return sectionName.value+'中还没有收藏'
  if(section.value==='demo')return '暂无示例资料。可导入六份示例，体验阅读与问答。'
  if(section.value==='personal')return '还没有个人资料。上传文档、拖入文件或新建一篇笔记。'
  return '还没有资料。可上传文档或导入示例。'
})
function resetFilters(){
  folder.value=scope.value=q.value=status.value=''
  page.value=1
}
function switchSection(key:Section){
  section.value=key
  tab.value='all'
  resetFilters()
}
async function flushOfflineNotes(){
 const uid=s.user, auth=token()
 if(!uid||!auth||!isOnline())return
 await drainPendingNotes(
  uid,
  ()=>({uid:s.user,token:token(),grant:sessionStorage.getItem('zx-grant')||''}),
  (item,headers)=>http.put('/api/knowledge/personal/'+item.id,new Blob(['# 离线笔记\n'+item.body]),{headers:{'Content-Type':'application/octet-stream',...headers},params:{expectedVersion:item.baseRevision,format:'md',name:'离线笔记-'+item.id+'.md'}}),
 )
}
const used=computed(()=>{
 const bytes=rows.value.reduce((n,r)=>n+Number(r.bytes||0),0)
 return bytes<1024?bytes+' B':bytes<1048576?(bytes/1024).toFixed(1)+' KB':(bytes/1048576).toFixed(2)+' MB'
})
const names: Record<string, string> = {
  trash:'回收站',
  pending: '等待索引',
  queued: '等待索引',
  ready: '可问答',
  failed: '处理失败',
  indexing: '索引中',
}
const filtered = computed(() =>
  localRows.value.filter(
    (x) =>
      ((tab.value==='trash')===(x.state==='trash')) &&
      (tab.value!=='stars'||x.favorite) &&
      (!folder.value||x.folder===folder.value||x.folder?.startsWith(folder.value+'/')) &&
      (!scope.value || x.scope === scope.value) &&
      (!status.value || x.state === status.value) &&
      (!q.value ||
        [x.name||x.id,x.folder,x.tags].join(' ').toLowerCase().includes(q.value.toLowerCase())),
  ),
)
let timer = 0,
  generation = 0,
  sequence = 0,
  pending = false
let retryAt=0, failures=0
function resumeSync(){
 if(!document.hidden && !pending && !busy.value && navigator.onLine) void read()
}
async function read() {
  const gen = generation,
    request = ++sequence
  pending = true
  try {
    const r = await http.get('/api/knowledge')
    if (gen !== generation || request !== sequence) return
    rows.value = r.data
    failed.value = false; failures=0; retryAt=0
    page.value = Math.min(
      page.value,
      Math.max(1, Math.ceil(filtered.value.length / 10)),
    )
    if (detailOpen.value && detail.value) {
      const item = rows.value.find(
        (x) => x.id === detail.value.id && x.scope === detail.value.scope,
      )
      if (item) detail.value = item
      else detailOpen.value = false
    }
    missing.value=false
    if (route.path==='/knowledge' && route.query.id && !drawer.value) {
      const d = rows.value.find(
        (x) =>
          x.id === route.query.id &&
          (!route.query.scope || route.query.scope === x.scope),
      )
      if (d) {
        if(!detailOpen.value||detail.value?.id!==d.id||detail.value?.scope!==d.scope){
          switchSection(sectionFor(d.scope))
          if(d.state==='trash')tab.value='trash'
        }
        detail.value = d
        detailOpen.value = true
      }else missing.value=true
    }
  } catch {
    if (gen === generation && request === sequence) {
      failed.value = true
      retryAt=performance.now()+Math.min(60000,5000*2**Math.min(failures++,4))
    }
  } finally {
    if (request === sequence) pending = false
    if (gen === generation && request === sequence) loading.value = false
  }
}
onActivated(() => {
  void flushOfflineNotes()
  window.addEventListener('online',resumeSync)
  document.addEventListener('visibilitychange',resumeSync)
  generation++
  read()
  timer = window.setInterval(() => {
    if (
      !document.hidden &&
      !pending &&
      !busy.value &&
      navigator.onLine && (failed.value ? performance.now()>=retryAt :
      rows.value.some((r) => !['ready', 'failed','trash'].includes(r.state)))
    )
      read()
  }, 5000)
})
onMounted(() => addEventListener('online', flushOfflineNotes))
onBeforeUnmount(() => removeEventListener('online', flushOfflineNotes))
function stop(){
  clearPreview()
  generation++
  clearInterval(timer)
  window.removeEventListener('online',resumeSync)
  document.removeEventListener('visibilitychange',resumeSync)
}
onDeactivated(stop)
onBeforeUnmount(stop)
watch(
  () => [route.query.id, route.query.scope],
  () => {
    if (route.path === '/knowledge') read()
  },
)
watch([scope, q, status,tab,folder], () => (page.value = 1))
function start(row?: any) {
  detailOpen.value = false
  target.value = row
  dest.value = row?.scope || 'personal'
  batch.value=[];file.value = undefined
  step.value = 0
  drawer.value = true
}
function dropFiles(e:DragEvent){
 if(!e.dataTransfer?.files.length||busy.value||drawer.value||failed.value)return
 start();batch.value=Array.from(e.dataTransfer.files);file.value=batch.value[0];next()
}
function pick(e: Event) {
  batch.value=Array.from((e.target as HTMLInputElement).files||[])
  file.value=batch.value[0]
}
function next() {
  if (
    !file.value ||
    batch.value.length>12 || batch.value.some(f=>!f.size||f.size>8*1024*1024||!/\.(pdf|docx?|xlsx?|txt|md)$/i.test(f.name)) ||
    !/^\w[\w-]{0,47}$/.test(dest.value) ||
    !/\.(pdf|docx?|xlsx?|txt|md)$/i.test(file.value.name)
  ) {
    ElMessage.warning(
      '请选择支持的文件（每次最多 12 份，单份最大 8 MB），知识域使用字母、数字、下划线或短横线',
    )
    return
  }
  step.value = 1
}
async function save() {
  if (!file.value || busy.value) return
  busy.value = true
  try {
    while(batch.value.length){
    const current=batch.value[0]
    const id = target.value?.id || roundRequestId()
    await http.put('/api/knowledge/' + dest.value + '/' + id, current, {
      headers: { 'Content-Type': 'application/octet-stream' },
      params: {
        expectedVersion: target.value?.version ?? 0,
        format: current.name.split('.').at(-1)?.toLowerCase(),
        name: current.name,
      },
    })
    batch.value.shift();file.value=batch.value[0]
    }
    note.value='';noteName.value=''
    switchSection(sectionFor(dest.value))
    scope.value=dest.value
    drawer.value = false
    await read()
    ElMessage.success('文档已保存，已刷新索引状态')
  } catch (e: any) {
    if (e.response?.status === 409) {
      drawer.value = false
      await read()
    }
  } finally {
    busy.value = false
  }
}
async function remove(row: any) {
  if (busy.value) return
  const confirmed = await ElMessageBox.confirm(
    '删除后将无法检索或下载这份文档。',
    '删除「' + row.name + '」',
  ).catch(() => false)
  if (!confirmed) return
  busy.value = true
  try {
    await http.delete('/api/knowledge/' + row.scope + '/' + row.id, {
      params: { expectedVersion: row.version },
    })
    detailOpen.value = false
    await router.replace('/knowledge')
    ElMessage.success('已从知识库移除')
  } catch {
  } finally {
    busy.value = false
    await read()
  }
}
async function retry(row: any) {
  if (busy.value) return
  busy.value = true
  try {
    await http.post(
      '/api/knowledge/' + row.scope + '/' + row.id + '/retry',
      null,
      { params: { expectedVersion: row.version } },
    )
    ElMessage.success('已使用原文件重新提交索引')
  } catch {
  } finally {
    busy.value = false
    await read()
  }
}
const previewText=ref(''),previewing=ref(false),previewIssue=ref('')
let previewJob:AbortController|undefined
function clearPreview(){previewJob?.abort();previewText.value=previewIssue.value='';previewing.value=false}
watch(()=>[detailOpen.value,detail.value?.id,detail.value?.scope,detail.value?.version].join('|'),clearPreview)
const editing=ref(false)
const fields=ref({name:'',folder:'',favorite:false,tags:''})
const folders=computed(()=>[...new Set<string>(localRows.value.flatMap(x=>x.folder?x.folder.split('/').map((_:any,i:number)=>x.folder.split('/').slice(0,i+1).join('/')):[]))])
function edit(){
 const r=detail.value
 fields.value={name:r.name,folder:r.folder||'',favorite:!!r.favorite,tags:r.tags||''}
 editing.value=true
}
async function change(action:string){
 const r=detail.value
 if(!r||busy.value)return
 if(action==='trash'&&!await ElMessageBox.confirm('移入回收站后，小知将不再检索这份资料。','移入回收站').catch(()=>false))return
 busy.value=true
 try{
  await http.post('/api/knowledge/'+r.scope+'/'+r.id+'/edit',{action,version:r.version,...(action==='edit'?fields.value:{})})
  editing.value=false
  if(action!=='edit')detailOpen.value=false
  await read()
  ElMessage.success(action==='edit'?'已保存':action==='trash'?'已移入回收站':'已恢复，正在重新索引')
 }finally{busy.value=false}
}
const samples=[
 ['摄影展活动策划','摄影展在图书馆总馆举行。志愿者提前 30 分钟布展，作品需标注题名与拍摄地点。'],
 ['羽毛球比赛报名说明','比赛地点为体育馆。双打项目由两名队员报名，须携带运动鞋和球拍。'],
 ['社团会议纪要','会议决定先完成海报校对，再由宣传组发布招募通知。物资组负责清点展架。'],
 ['大数据课程复习笔记','HDFS 将文件切分为块。NameNode 管理命名空间，DataNode 保存实际数据块。'],
 ['活动经费预算','展板 6 块，每块 40 元。印刷 120 元。物料预算合计 360 元。'],
 ['校园活动时间安排','周五 16:00 在讲堂群彩排。周六 09:00 到图书馆东馆参加阅读交流。']
]
async function examples(){
 if(busy.value||loading.value||failed.value)return
 if(!await ElMessageBox.confirm('将六份练习文档添加到「示例资料」。已有同名文件会跳过，包括回收站中的文件。','导入演示资料').catch(()=>false))return
 const gen=generation
 let added=0
 busy.value=true
 try{
  for(const [title,text] of samples){
   const name='示例 · '+title+'.md'
   if(rows.value.some(r=>r.scope==='demo'&&r.name===name))continue
   if(generation!==gen)return
   await http.put('/api/knowledge/demo/'+roundRequestId(),new Blob(['# '+title+'\n'+text+'\n仅供功能体验，非校方通知。']),{headers:{'Content-Type':'application/octet-stream'},params:{expectedVersion:0,format:'md',name}})
   added++
  }
  if(generation!==gen)return
  switchSection('demo')
  if(!added&&rows.value.some(r=>isExample(r.scope)&&r.state==='trash'))ElMessage.info('同名示例已存在，可从示例分区的回收站恢复。')
  else ElMessage.success(added?'已导入 '+added+' 份示例资料':'已导入全部示例，没有重复添加。')
 }catch{if(added&&gen===generation)switchSection('demo')}
 finally{busy.value=false;if(gen===generation)await read()}
}
async function preview(row:any){
 clearPreview()
 const job=new AbortController()
 previewJob=job
 previewing.value=true
 const options={signal:job.signal,validateStatus:(code:number)=>code>=200&&code<300||code===404}
 const unavailable='暂时无法预览这份资料。文件可能已移除或预览尚未生成，请刷新列表核对。'
 try{
  if(!/\.(txt|md)$/i.test(row.name)){
   const r=await http.get('/api/knowledge/'+row.scope+'/'+row.id+'/preview',options)
   if(job.signal.aborted)return
   if(r.status===404){previewIssue.value=unavailable;return}
   if(!job.signal.aborted)previewText.value=r.data.sources.map((v:any)=>v.location+'\n'+v.text).join('\n\n')||'暂无可预览文本'
   return
  }
  const r=await http.get('/api/knowledge/'+row.scope+'/'+row.id,{...options,params:{download:true},responseType:'blob'})
  if(job.signal.aborted)return
  if(r.status===404){previewIssue.value=unavailable;return}
  const text=await r.data.slice(0,100000).text()
  if(!job.signal.aborted)previewText.value=(text||'空文件')+(r.data.size>100000?'…（仅预览前 100 KB）':'')
 }catch{if(!job.signal.aborted)previewIssue.value='预览未完成，请检查连接后重试。'}
 finally{if(!job.signal.aborted)previewing.value=false}
}
async function get(row: any) {
  const r = await http.get('/api/knowledge/' + row.scope + '/' + row.id, {
    params: { download: true },
    responseType: 'blob',
  })
  download(r.data, row.name)
}
</script>
<template>
  <div class="pagetitle library-title">
    <h1>我的隐私库</h1>
    <el-button type="primary" :icon="Upload" @click="start()"
      >上传文档</el-button
    >
  </div>
  <section class="panel library" @dragover.prevent @drop.prevent="dropFiles">
    <nav class="partitions" aria-label="资料分区">
      <button v-for="part in sections" :key="part.key" :data-testid="'knowledge-'+part.key"
        :aria-pressed="section===part.key" @click="switchSection(part.key)">
        <component :is="part.icon" :size="20" aria-hidden="true"/>
        <strong>{{part.name}}</strong>
        <span>{{failed||loading?'—':part.count+' 份'}}</span>
      </button>
    </nav>
    <div class="shelf">
      <span v-if="!failed&&!loading">{{sectionName}} · {{localRows.filter(r=>r.state==='ready').length}} 份可检索</span>
      <button type="button" data-testid="knowledge-all" :aria-pressed="section==='all'" @click="switchSection('all')">跨分区查看</button>
      <span class="storage" v-if="!failed&&!loading">总用量 {{used}} / 64 MB</span>
    </div>
    <div class="library-actions">
      <el-button :disabled="busy||failed" @click="noteOpen=true">新建笔记 · 图片转文字</el-button>
      <el-button type="primary" plain data-testid="knowledge-import" :disabled="busy||loading||failed" @click="examples">导入演示资料</el-button>
    </div>
    <p class="library-tip" v-if="section==='demo'">这里的示例仅供体验。导入会补充六份练习文档，跳过同名文件，不会写入个人分区。</p>
    <p class="library-tip" v-else-if="rows.some(r=>r.portable)">小知按关键词查找原文。打开问答中的引用可核对出处。</p>
    <el-alert v-if="missing&&!failed" data-testid="knowledge-missing" type="warning" title="找不到这份引用资料。请核对当前账号，或刷新列表查看文件是否仍在。" @close="router.replace('/knowledge')"/>
    <div class="shelf-tabs">
      <button v-for="item in [['all','全部资料'],['stars','收藏'],['trash','回收站']]" :key="item[0]" :aria-pressed="tab===item[0]" :class="{selected:tab===item[0]}" @click="tab=item[0];status=''">{{item[1]}}</button>
      <button @click="grid=!grid">{{grid?'列表视图':'网格视图'}}</button>
    </div>
    <div class="filters library-filters">
      <el-select v-if="folders.length" clearable v-model="folder" placeholder="所有文件夹"><el-option v-for="f in folders" :value="f" :key="f"/></el-select>
      <el-input
        v-model="q"
        :prefix-icon="Search"
        clearable
        placeholder="搜索名称、目录或标签"
      /><el-select v-if="domains.length>1||scope" v-model="scope" clearable placeholder="全部知识域"
        ><el-option
          v-for="v in domains"
          :key="v"
          :label="v==='personal'||v==='demo'?domainLabel(v)+' · '+v:v"
          :value="v" /></el-select
      ><el-select v-if="tab!=='trash'" v-model="status" clearable placeholder="索引状态"
        ><el-option
          v-for="k in Object.keys(names).filter(key=>key!=='trash')"
          :key="k" :label="names[k]"
          :value="k" /></el-select
      ><el-button :disabled="busy" @click="read">刷新</el-button>
    </div>
    <el-skeleton v-if="loading" :rows="5" animated /><el-result
      v-else-if="failed"
      icon="warning"
      title="知识库暂时无法同步，联网后将自动重试"
      ><template #extra
        ><el-button @click="read">重新连接</el-button></template
      ></el-result>
    <el-empty v-else-if="!filtered.length" data-testid="knowledge-empty" :image-size="86" :description="emptyText">
      <el-button v-if="hasFilters" @click="resetFilters">清除筛选</el-button>
      <el-button v-else-if="section==='personal'&&tab==='all'" @click="switchSection('demo')">看看示例资料</el-button>
      <el-button v-else-if="section==='demo'&&tab==='all'" :disabled="busy" @click="examples">导入六份示例</el-button>
    </el-empty>
    <div v-else-if="grid" class="books">
     <button v-for="r in filtered.slice((page-1)*10,page*10)" :key="r.scope+r.id" @click="detail=r;detailOpen=true">
      <small>{{r.favorite?'★ ':''}}{{domainLabel(r.scope)}}{{r.folder?' / '+r.folder:''}}</small>
      <b>{{r.name}}</b><span>{{r.tags}}</span>
      <footer>{{(r.ext||r.name?.split('.').pop()||'文件').toUpperCase()}} · v{{r.version}}　{{names[r.state]||r.state}}</footer>
     </button>
    </div>
    <el-table
      v-else
      :data="filtered.slice((page - 1) * 10, page * 10)"
      @row-click="
        (r: any) => {
          detail = r
          detailOpen = true
        }
      "
      ><el-table-column
        prop="name"
        label="文件名"
        min-width="200" /><el-table-column
        prop="scope"
        label="知识域" min-width="110"><template #default="{row}">{{domainLabel(row.scope)}}</template></el-table-column><el-table-column
        prop="version"
        label="版本" /><el-table-column label="索引状态"
        ><template #default="{ row }">{{
          names[row.state] || row.state
        }}</template></el-table-column
      ><template #empty
        ><el-empty description="暂无符合条件的文档" /></template></el-table
    ><el-pagination
      v-model:current-page="page"
      :total="filtered.length"
      layout="total, prev, pager, next"
    />
  </section>
  <el-drawer
    v-model="drawer"
    :title="target ? '更新文档' : '上传文档'"
    size="min(480px,95vw)"
    ><el-steps :active="step" simple
      ><el-step title="选择文件" /><el-step title="确认索引"
    /></el-steps>
    <div v-if="!step">
      <label>知识域<el-input v-model="dest" :disabled="!!target" /></label
      ><label
        >文档<input
          type="file" :multiple="!target"
          accept=".pdf,.doc,.docx,.xls,.xlsx,.txt,.md"
          @change="pick" /></label
      ><el-button type="primary" @click="next">下一步</el-button>
    </div>
    <div v-else>
      <h2 v-for="f in batch">{{ f.name }}</h2>
      <p>{{domainLabel(dest)}} · 知识域 {{ dest }} · 共 {{batch.length}} 份</p>
      <el-button @click="step = 0">返回</el-button
      ><el-button type="primary" :loading="busy" @click="save"
        >保存并建立索引</el-button
      >
    </div></el-drawer
  >
  <el-drawer
    @close="!drawer && route.query.id && router.replace('/knowledge')"
    v-model="detailOpen"
    title="文档详情"
    size="min(480px,95vw)"
    ><template v-if="detail"
      ><h2>{{ detail.name }}</h2>
      <p>
        {{ domainLabel(detail.scope) }} · 版本 {{ detail.version }} ·
        {{ names[detail.state] || detail.state }}
      </p>
      <el-alert
        v-if="detail.state === 'failed'"
        type="warning"
        :closable="false"
        title="索引失败，暂时无法用于问答。可重试原文件，或更新为可提取文字的文件。"
      />
      <p v-else-if="!['ready','trash'].includes(detail.state)">
        正在处理文档。此页会自动刷新，完成后即可用于问答。
      </p>
      <p v-if="detail.state==='ready'">问答将在「{{ detail.scope }}」中检索 {{ rows.filter(x=>x.scope===detail.scope && x.state==='ready').length }} 份已就绪文档。请对照回答下方的引用核实来源。</p>
      <p v-if="detail.history">历史文件 · 保留最近三版
       <el-button link v-for="n in detail.history.split(',')" @click="previous(detail,n)">下载 v{{n}}</el-button>
      </p>
      <div v-if="detail.state==='trash'" class="actions"><el-button @click="change('restore')">恢复文件</el-button><el-button type="danger" @click="remove(detail)">永久删除</el-button></div>
      <div v-else class="actions">
        <el-button @click="edit">整理资料</el-button>
        <el-button
          v-if="detail.state === 'failed'"
          type="primary"
          :loading="busy"
          @click="retry(detail)"
          >重试索引</el-button
        >
        <el-button v-if="detail.state==='ready'" :loading="previewing" @click="previewText?clearPreview():preview(detail)">{{previewText?'关闭预览':'在线阅读'}}</el-button>
        <el-button @click="get(detail)">下载</el-button
        ><el-button @click="start(detail)">更新文件</el-button
        ><el-button
          :disabled="detail.state !== 'ready'"
          @click="router.push('/chat?scope=' + detail.scope)"
          >基于此域问答</el-button
        ><el-button type="danger" plain @click="detail.portable?change('trash'):remove(detail)">{{detail.portable?'移入回收站':'删除'}}</el-button>
      </div>
      <div v-if="previewIssue" role="alert" data-testid="knowledge-preview-issue" class="preview-issue">
        <p>{{previewIssue}}</p>
        <el-button @click="read">刷新列表</el-button>
        <el-button @click="preview(detail)" :disabled="previewing">重试预览</el-button>
      </div>
      <Review v-if="detailOpen && detail.state==='ready'" :key="detail.id"/>
      <pre v-if="previewText" class="reader">{{previewText}}</pre></template
    ></el-drawer>
  <el-dialog v-model="noteOpen" title="新建笔记" width="min(520px,94vw)">
    <el-input placeholder="笔记标题" v-model="noteName" maxlength="120"/>
    <ImageReader v-model="note" :limit="20000"/>
    <el-input v-model="note" type="textarea" :rows="9" placeholder="输入笔记或导入图片中的文字" maxlength="20000"/>
    <template #footer><el-button type="primary" :disabled="!noteName.trim()||!note.trim()" @click="importNote">确认内容</el-button></template>
  </el-dialog>
  <el-dialog v-model="editing" title="整理资料" width="min(430px,94vw)">
    <el-form label-position="top">
      <el-form-item label="名称 · 保留扩展名"><el-input v-model="fields.name" maxlength="180"/></el-form-item>
      <el-form-item label="文件夹 · 用 / 分层"><el-input v-model="fields.folder" placeholder="课程/大数据" maxlength="100"/></el-form-item>
      <el-form-item label="标签"><el-input v-model="fields.tags" maxlength="120"/></el-form-item>
      <el-checkbox v-model="fields.favorite">加入收藏</el-checkbox>
    </el-form>
    <template #footer><el-button type="primary" :loading="busy" @click="change('edit')">保存整理</el-button></template>
  </el-dialog>
</template>

<style scoped>
.library-title{flex-wrap:wrap}
.partitions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.partitions button{display:flex;align-items:center;gap:10px;padding:17px;color:var(--ink);border:1px solid var(--line);background:var(--surface);border-radius:14px;text-align:left;font-size:16px}
.partitions button[aria-pressed=true]{border-color:var(--el-color-primary);color:var(--el-color-primary);background:var(--soft);box-shadow:inset 0 0 0 1px var(--el-color-primary)}
.partitions span{margin-left:auto;font-size:15px;font-variant-numeric:tabular-nums;white-space:nowrap}
.shelf,.shelf-tabs,.library-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.library-actions :deep(.el-button){margin:0;min-height:38px}
.shelf,.library-tip{font-size:13px;color:var(--muted);margin:10px 0 14px;line-height:1.6}
.shelf button{background:transparent;color:var(--el-color-primary);border:0;padding:5px 0}
.shelf button[aria-pressed=true]{font-weight:700;text-decoration:underline}
.storage{margin-left:auto}
.shelf-tabs{margin:14px 0 12px;border-bottom:1px solid var(--line)}
.preview-issue{background:var(--soft);border-radius:12px;padding:12px;margin-top:12px}
.preview-issue p{margin:0 0 12px}
.shelf-tabs button,.books button{background:none;color:inherit;cursor:pointer;border:none}
.shelf-tabs button{padding:10px 3px;border-bottom:2px solid transparent}
.shelf-tabs .selected{border-color:#8872da;color:var(--el-color-primary)}
.shelf-tabs button:last-child{margin-left:auto}
.books{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:16px;margin:20px 0}
.books button{display:flex;flex-direction:column;gap:10px;text-align:left;min-height:160px;padding:18px;border:1px solid var(--line);border-radius:15px;overflow-wrap:anywhere;background:linear-gradient(120deg,#8178cc12,transparent)}
.books button:hover{border-color:var(--el-color-primary)}.books small,.books footer{color:var(--muted);font-size:13px}.books footer{margin-top:auto}.books b{font-size:17px}.books button:nth-child(3n+2){background:linear-gradient(120deg,#ff97631c,transparent)}
.reader{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8}
@media(max-width:620px){
 .partitions{gap:8px}.partitions button{display:grid;grid-template-columns:18px 1fr;gap:5px 7px;padding:11px 9px;font-size:14px}
 .partitions span{grid-column:2;margin:0;font-size:14px}
 .shelf{gap:3px 10px}.storage{margin-left:0}
 .library-actions,.shelf-tabs{gap:6px}
 .shelf-tabs button{font-size:13px;padding:10px 1px}
 .library-actions :deep(.el-button){flex:auto;padding-inline:9px;font-size:13px}
 .library-filters :deep(.el-input),.library-filters :deep(.el-select){min-width:0;max-width:100%}
 .library-filters>:deep(.el-input){flex-basis:100%}
 .library-filters>:deep(.el-select){flex:1 1 118px}
 .library :deep(.el-pagination){flex-wrap:wrap;gap:5px}
}
</style>
