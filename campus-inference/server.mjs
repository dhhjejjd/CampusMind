import fs from 'node:fs'
import http from 'node:http'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export async function startLocalInferenceServer({ getLlama, LlamaChatSession }) {
  const name = process.env.CAMPUS_LLM_MODEL || 'qwen2.5-1.5b'
  const port = Number(process.env.CAMPUS_LLM_PORT || 11435)
  const modelPath = process.env.CAMPUS_GGUF || path.resolve(process.cwd(), '.runtime/models/qwen2.5-1.5b.gguf')
  if (!fs.existsSync(modelPath)) {
    console.error(`Local GGUF model not found at ${modelPath}. Set CAMPUS_GGUF to a valid .gguf file path.`)
    process.exit(2)
  }
  const llama = await getLlama({ gpu: false, build: 'never' })
  const model = await llama.loadModel({ modelPath })
  const ctx = await model.createContext({ contextSize: 8192, threads: 4 })
  const seq = ctx.getSequence()
  let busy = false
  const allowedHosts = new Set([`127.0.0.1:${port}`, `localhost:${port}`])
  const server = http.createServer(async (req, res) => {
    res.setHeader('Cache-Control', 'no-store')
    const json = (code, obj) => {
      res.writeHead(code, { 'Content-Type': 'application/json' })
      res.end(JSON.stringify(obj))
    }
    if (req.headers.origin || !allowedHosts.has(req.headers.host || '')) return json(403, {})
    if (req.url === '/v1/models') return json(200, { data: [{ id: name }] })
    if (req.url === '/health') return json(200, { busy })
    if (req.url !== '/v1/chat/completions' || req.method !== 'POST') return json(404, {})
    if (busy) return json(429, {})
    busy = true
    let session, timer
    try {
      let body = ''
      req.setEncoding('utf8')
      for await (const chunk of req) {
        body += chunk
        if (body.length > 64000) return json(413, {})
      }
      const b = JSON.parse(body),
        ms = b.messages
      if (b.model !== name || !Array.isArray(ms) || ms.at(-1)?.role !== 'user') return json(400, {})
      const sys = ms[0].role === 'system' ? ms.shift().content : 'You are a helpful assistant.'
      const q = ms.pop().content
      const grammar =
        b.response_format?.type === 'json_schema'
          ? await llama.createGrammarForJsonSchema(b.response_format.json_schema.schema)
          : undefined
      await seq.clearHistory()
      session = new LlamaChatSession({ contextSequence: seq, systemPrompt: sys })
      if (ms.length) {
        session.setChatHistory([
          { type: 'system', text: sys },
          ...ms.map((m) =>
            m.role === 'assistant' ? { type: 'model', response: [m.content] } : { type: 'user', text: m.content },
          ),
        ])
      }
      const ac = new AbortController()
      timer = setTimeout(() => ac.abort(), 65000)
      res.on('close', () => ac.abort())
      const out = await session.prompt(q, {
        signal: ac.signal,
        grammar,
        maxTokens: Math.min(400, b.max_tokens || 256),
        temperature: b.temperature ?? 0.1,
        onTextChunk(content) {
          if (!b.stream) return
          if (!res.headersSent) res.writeHead(200, { 'Content-Type': 'text/event-stream' })
          res.write('data: ' + JSON.stringify({ choices: [{ delta: { content } }] }) + '\n\n')
        },
      })
      if (b.stream) res.end('data: [DONE]\n\n')
      else json(200, { model: name, choices: [{ message: { role: 'assistant', content: out } }] })
    } catch (e) {
      console.error(e.name)
      if (!res.headersSent) json(503, {})
      else res.end()
    } finally {
      clearTimeout(timer)
      session?.dispose({ disposeSequence: false })
      busy = false
    }
  })
  server.listen(port, '127.0.0.1', () => console.log(`Local CPU inference ready on 127.0.0.1:${port} (${name})`))
  return server
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { getLlama, LlamaChatSession } = await import('node-llama-cpp')
  await startLocalInferenceServer({ getLlama, LlamaChatSession })
}
