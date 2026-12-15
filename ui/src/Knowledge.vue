<script setup lang="ts">
import { computed, ref, onActivated, onDeactivated, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Upload, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { http, download } from './http'
import { useCampus } from './store'
import ImageReader from './ImageReader.vue'
const note=ref(''),noteName=ref(''),noteOpen=ref(false)
function importNote(){
 const name=noteName.value.trim().replace(/[\\/:*?"<>|]/g,'_')
 if(!name||!note.value.trim())return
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
  rows.value.filter(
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
    if (route.query.id && !drawer.value) {
      const d = rows.value.find(
        (x) =>
          x.id === route.query.id &&
          (!route.query.scope || route.query.scope === x.scope),
      )
      if (d) {
        detail.value = d
        detailOpen.value = true
      }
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
onDeactivated(() => {
  clearPreview()
  generation++
  clearInterval(timer)
  window.removeEventListener('online',resumeSync)
  document.removeEventListener('visibilitychange',resumeSync)
})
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
    const id = target.value?.id || crypto.randomUUID()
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
    note.value='';noteName.value='';scope.value=dest.value;tab.value='all';q.value='';status.value='';folder.value=''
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
const previewText=ref(''),previewing=ref(false)
let previewJob:AbortController|undefined
function clearPreview(){previewJob?.abort();previewText.value='';previewing.value=false}
watch(()=>[detailOpen.value,detail.value?.id,detail.value?.scope,detail.value?.version].join('|'),clearPreview)
const editing=ref(false)
const fields=ref({name:'',folder:'',favorite:false,tags:''})
const folders=computed(()=>[...new Set<string>(rows.value.flatMap(x=>x.folder?x.folder.split('/').map((_:any,i:number)=>x.folder.split('/').slice(0,i+1).join('/')):[]))])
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
 if(!await ElMessageBox.confirm('向独立的 demo 资料分区添加六份示例。不会覆盖同名文件，均可删除。','导入演示资料').catch(()=>false))return
 busy.value=true
 try{
  for(const [title,text] of samples){
   const name='示例 · '+title+'.md'
   if(rows.value.some(r=>r.scope==='demo'&&r.name===name))continue
   await http.put('/api/knowledge/demo/'+crypto.randomUUID(),new Blob(['# '+title+'\n'+text+'\n仅供功能体验，非校方通知。']),{headers:{'Content-Type':'application/octet-stream'},params:{expectedVersion:0,format:'md',name}})
  }
  scope.value='demo';tab.value='all';folder.value='';q.value='';status.value=''
 }finally{busy.value=false;await read()}
}
async function preview(row:any){
 clearPreview()
 const job=new AbortController()
 previewJob=job
 previewing.value=true
 try{
  if(!/\.(txt|md)$/i.test(row.name)){
   const r=await http.get('/api/knowledge/'+row.scope+'/'+row.id+'/preview',{signal:job.signal})
   if(!job.signal.aborted)previewText.value=r.data.sources.map((v:any)=>v.location+'\n'+v.text).join('\n\n')||'暂无可预览文本'
   return
  }
  const r=await http.get('/api/knowledge/'+row.scope+'/'+row.id,{params:{download:true},responseType:'blob',signal:job.signal})
  const text=await r.data.slice(0,100000).text()
  if(!job.signal.aborted)previewText.value=(text||'空文件')+(r.data.size>100000?'…（仅预览前 100 KB）':'')
 }finally{if(!job.signal.aborted)previewing.value=false}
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
  <div class="pagetitle">
    <h1>我的隐私库</h1>
    <el-button type="primary" :icon="Upload" @click="start()"
      >上传文档</el-button
    >
  </div>
  <section class="panel" @dragover.prevent @drop.prevent="dropFiles">
    <div class="shelf">
      <div><strong>{{rows.filter(r=>r.state!=='trash').length}} 份资料</strong><p>{{rows.filter(r=>r.state==='ready').length}} 份可检索 · 已用 {{used}} / 64 MB</p></div>
      <el-button :disabled="busy||failed" @click="noteOpen=true">新建笔记 · 图片转文字</el-button>
      <el-button v-if="!failed" :disabled="busy||loading" @click="examples">导入演示资料</el-button>
    </div>
    <p v-if="rows.some(r=>r.portable)" style="color:var(--muted)">本地资料模式 · 小知按关键词查找原文，点击引用可核对出处。</p>
    <div class="shelf-tabs">
      <button v-for="item in [['all','全部资料'],['stars','收藏'],['trash','回收站']]" :class="{selected:tab===item[0]}" @click="tab=item[0]">{{item[1]}}</button>
      <button @click="grid=!grid">{{grid?'列表视图':'网格视图'}}</button>
    </div>
    <div class="filters">
      <el-select v-if="folders.length" clearable v-model="folder" placeholder="所有文件夹"><el-option v-for="f in folders" :value="f" :key="f"/></el-select>
      <el-input
        v-model="q"
        :prefix-icon="Search"
        clearable
        placeholder="搜索名称、目录或标签"
      /><el-select v-model="scope" clearable placeholder="全部知识域"
        ><el-option
          v-for="v in [...new Set(rows.map((r) => r.scope))]"
          :key="v"
          :value="v" /></el-select
      ><el-select v-model="status" clearable placeholder="索引状态"
        ><el-option
          v-for="(v, k) in names"
          :key="k"
          :label="v"
          :value="k" /></el-select
      ><el-button @click="read">刷新</el-button>
    </div>
    <el-skeleton v-if="loading" :rows="5" animated /><el-result
      v-else-if="failed"
      icon="warning"
      title="知识库暂时无法同步，联网后将自动重试"
      ><template #extra
        ><el-button @click="read">重新连接</el-button></template
      ></el-result>
    <el-empty v-else-if="!filtered.length" :description="!rows.length?'拖入文件或上传第一份资料，也可导入示例体验问答':tab==='trash'?'回收站中没有匹配的文件':'没有匹配的资料'"/>
    <div v-else-if="grid" class="books">
     <button v-for="r in filtered.slice((page-1)*10,page*10)" :key="r.scope+r.id" @click="detail=r;detailOpen=true">
      <small>{{r.favorite?'★ ':''}}{{r.folder||({personal:'个人资料',demo:'演示资料'} as any)[r.scope]||r.scope}}</small>
      <b>{{r.name}}</b><span>{{r.tags}}</span>
      <footer>{{r.ext.toUpperCase()}} · v{{r.version}}　{{names[r.state]||r.state}}</footer>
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
        label="知识域" /><el-table-column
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
      <p>{{ dest }} · 共 {{batch.length}} 份</p>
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
        {{ detail.scope }} · 版本 {{ detail.version }} ·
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
      </div><pre v-if="previewText" class="reader">{{previewText}}</pre></template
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
.shelf,.shelf-tabs{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:18px}
.shelf{justify-content:space-between}.shelf strong{font-size:23px}.shelf p{margin:6px 0;color:var(--muted)}
.shelf-tabs button,.books button{background:none;color:inherit;cursor:pointer;border:none}
.shelf-tabs button{padding:10px 3px;border-bottom:2px solid transparent}
.shelf-tabs .selected{border-color:#8872da;color:var(--el-color-primary)}
.shelf-tabs button:last-child{margin-left:auto}
.books{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:16px;margin:20px 0}
.books button{display:flex;flex-direction:column;gap:10px;text-align:left;min-height:160px;padding:18px;border:1px solid var(--line);border-radius:15px;overflow-wrap:anywhere;background:linear-gradient(120deg,#8178cc12,transparent)}
.books button:hover{border-color:var(--el-color-primary)}.books small,.books footer{color:var(--muted);font-size:13px}.books footer{margin-top:auto}.books b{font-size:17px}.books button:nth-child(3n+2){background:linear-gradient(120deg,#ff97631c,transparent)}
.reader{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8}
</style>
