import { getLlama, LlamaChatSession } from './runtime/package/dist/index.js'
import { startLocalInferenceServer } from '../campus-inference/server.mjs'

await startLocalInferenceServer({ getLlama, LlamaChatSession })
