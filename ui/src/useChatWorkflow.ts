import { computed, ref, watch, type Ref } from 'vue'
import type ChatDailyBriefing from './ChatDailyBriefing.vue'
import type AgentWorkflowPanel from './AgentWorkflowPanel.vue'
import { shouldAutoRouteWorkflow, workflowEligible } from './agentWorkflowRouting'

export function useChatWorkflow(options: {
  user: Readonly<Ref<string>>
  staffMode: Readonly<Ref<boolean>>
  mode: Ref<string>
  graph: Ref<boolean>
  tid: Ref<string>
  q: Ref<string>
  chatBusy: Readonly<Ref<boolean>>
  toolsOpen: Ref<boolean>
  clearComposer: () => void
}) {
  const { user, staffMode, mode, graph, tid, q, chatBusy, toolsOpen, clearComposer } = options
  const dailyBriefing = ref<InstanceType<typeof ChatDailyBriefing>>()
  const briefingOwner = computed(() => !staffMode.value && mode.value === 'regular' && !graph.value &&
    !sessionStorage.getItem('zx-grant') ? user.value : '')
  const agentWorkflowPanel = ref<InstanceType<typeof AgentWorkflowPanel>>()
  const workflowImageInput = ref<HTMLInputElement>()
  const workflowCameraInput = ref<HTMLInputElement>()
  const touchDevice = window.matchMedia('(any-pointer: coarse)').matches
  const workflowContext = computed(() => ({
    staffMode: staffMode.value,
    mode: mode.value,
    graph: graph.value,
  }))
  const workflowCandidate = computed(() => workflowEligible(q.value, workflowContext.value))
  const workflowIntent = computed(() => shouldAutoRouteWorkflow(q.value, workflowContext.value))
  const workflowBusy = computed(() => chatBusy.value || !!agentWorkflowPanel.value?.busy)
  // Initial history resolution supplies the first thread ID. Later switches must
  // discard transient OCR text, selections and any outstanding file picker.
  const workflowThread = ref('')
  watch(tid, (id, previous) => { if (previous) workflowThread.value = id }, { flush: 'sync' })
  const workflowOwner = computed(() => JSON.stringify([user.value, workflowThread.value]))

  async function routeWorkflow(text = q.value.trim()) {
    const panel = agentWorkflowPanel.value
    if (!workflowCandidate.value || workflowBusy.value || !panel) return
    const routed = await panel.parseUtterance(text)
    if (routed && panel === agentWorkflowPanel.value && q.value.trim() === text) {
      clearComposer()
    }
  }

  function openWorkflowImagePicker(input?: HTMLInputElement) {
    if (!workflowBusy.value && agentWorkflowPanel.value) input?.click()
  }
  async function handleWorkflowFile(file: File) {
    const panel = agentWorkflowPanel.value
    if (!file || workflowBusy.value || !panel) return
    if (await panel.parseImage(file) && panel === agentWorkflowPanel.value) toolsOpen.value = false
  }
  async function handleWorkflowImage(event: Event) {
    const input = event.target as HTMLInputElement
    const file = input.files?.[0]
    input.value = ''
    if (!file || ![workflowImageInput.value, workflowCameraInput.value].includes(input)) return
    await handleWorkflowFile(file)
  }

  return {
    dailyBriefing, briefingOwner, agentWorkflowPanel, workflowImageInput, workflowCameraInput, touchDevice,
    workflowCandidate, workflowIntent, workflowBusy, workflowOwner,
    routeWorkflow, openWorkflowImagePicker, handleWorkflowImage, handleWorkflowFile,
  }
}
