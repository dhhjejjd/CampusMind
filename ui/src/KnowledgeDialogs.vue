<script setup lang="ts">
import ImageReader from './ImageReader.vue'
import { domainLabel } from './knowledgeHelpers'

defineProps<{
  drawer: boolean
  target?: any
  step: number
  dest: string
  batch: File[]
  busy: boolean
  noteOpen: boolean
  noteName: string
  note: string
  editing: boolean
  fields: { name: string; folder: string; favorite: boolean; tags: string }
}>()

const emit = defineEmits<{
  'update:drawer': [value: boolean]
  'update:step': [value: number]
  'update:dest': [value: string]
  'update:noteOpen': [value: boolean]
  'update:noteName': [value: string]
  'update:note': [value: string]
  'update:editing': [value: boolean]
  pick: [event: Event]
  next: []
  save: []
  importNote: []
  saveEdit: []
}>()
</script>

<template>
  <el-drawer :model-value="drawer" :title="target ? '更新文档' : '上传文档'" size="min(480px,95vw)" @update:model-value="emit('update:drawer', $event)">
    <el-steps :active="step" simple>
      <el-step title="选择文件" />
      <el-step title="确认索引" />
    </el-steps>
    <div v-if="!step">
      <label>知识域<el-input :model-value="dest" :disabled="!!target" @update:model-value="emit('update:dest', $event)" /></label>
      <label>
        文档
        <input type="file" :multiple="!target" accept=".pdf,.doc,.docx,.xls,.xlsx,.txt,.md" @change="emit('pick', $event)" />
      </label>
      <el-button type="primary" @click="emit('next')">下一步</el-button>
    </div>
    <div v-else>
      <h2 v-for="f in batch" :key="f.name">{{ f.name }}</h2>
      <p>{{ domainLabel(dest) }} · 知识域 {{ dest }} · 共 {{ batch.length }} 份</p>
      <el-button @click="emit('update:step', 0)">返回</el-button>
      <el-button type="primary" :loading="busy" @click="emit('save')">保存并建立索引</el-button>
    </div>
  </el-drawer>

  <el-dialog :model-value="noteOpen" title="新建笔记" width="min(520px,94vw)" @update:model-value="emit('update:noteOpen', $event)">
    <el-input :model-value="noteName" placeholder="笔记标题" maxlength="120" @update:model-value="emit('update:noteName', $event)" />
    <ImageReader :model-value="note" :limit="20000" @update:model-value="emit('update:note', $event)" />
    <el-input :model-value="note" type="textarea" :rows="9" placeholder="输入笔记或导入图片中的文字" maxlength="20000" @update:model-value="emit('update:note', $event)" />
    <template #footer>
      <el-button type="primary" :disabled="!noteName.trim() || !note.trim()" @click="emit('importNote')">确认内容</el-button>
    </template>
  </el-dialog>

  <el-dialog :model-value="editing" title="整理资料" width="min(430px,94vw)" @update:model-value="emit('update:editing', $event)">
    <el-form label-position="top">
      <el-form-item label="名称 · 保留扩展名"><el-input v-model="fields.name" maxlength="180" /></el-form-item>
      <el-form-item label="文件夹 · 用 / 分层"><el-input v-model="fields.folder" placeholder="课程/大数据" maxlength="100" /></el-form-item>
      <el-form-item label="标签"><el-input v-model="fields.tags" maxlength="120" /></el-form-item>
      <el-checkbox v-model="fields.favorite">加入收藏</el-checkbox>
    </el-form>
    <template #footer>
      <el-button type="primary" :loading="busy" @click="emit('saveEdit')">保存整理</el-button>
    </template>
  </el-dialog>
</template>
