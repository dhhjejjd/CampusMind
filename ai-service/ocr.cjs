'use strict'

// The gateway sends a re-encoded grayscale PNG. Models and the WASM core are
// resolved from local node_modules only. No URL, CDN or remote language pack is
// accepted by this worker.
const { readFileSync } = require('node:fs')
const readline = require('node:readline')
const { dirname } = require('node:path')
const { createWorker, OEM, PSM } = require('tesseract.js')
const langPath = dirname(require.resolve('@tesseract.js-data/chi_sim/4.0.0/chi_sim.traineddata.gz'))
const corePath = require.resolve('tesseract.js-core/tesseract-core.wasm.js')

let worker = null

async function getWorker() {
  if (worker) return worker
  worker = await createWorker('chi_sim', OEM.LSTM_ONLY, {
    langPath,
    corePath,
    cacheMethod: 'none',
    errorHandler: () => {}
  })
  await worker.setParameters({ tessedit_pageseg_mode: PSM.SINGLE_BLOCK })
  return worker
}

async function resetWorker() {
  const current = worker
  worker = null
  if (current) {
    try { await current.terminate() } catch (_) { /* next request gets a clean worker */ }
  }
}

async function recognize(image) {
  const current = await getWorker()
  try {
    const { data } = await current.recognize(image)
    return data.text
  } catch (error) {
    await resetWorker()
    throw error
  }
}

async function oneShot() {
  try {
    process.stdout.write(await recognize(readFileSync(0)))
  } catch (_) {
    process.exitCode = 1
  } finally {
    await resetWorker()
  }
}

async function persistent() {
  const input = readline.createInterface({ input: process.stdin, crlfDelay: Infinity })
  let chain = Promise.resolve()
  input.on('line', (line) => {
    chain = chain.then(async () => {
      try {
        const request = JSON.parse(line)
        if (!request || typeof request.png !== 'string') throw new Error('invalid request')
        const text = await recognize(Buffer.from(request.png, 'base64'))
        process.stdout.write(JSON.stringify({ ok: true, text }) + '\n')
      } catch (_) {
        process.stdout.write(JSON.stringify({ ok: false }) + '\n')
      }
    })
  })
  await new Promise((resolve) => input.once('close', resolve))
  await chain
  await resetWorker()
}

if (process.argv.includes('--persistent')) persistent().catch(() => process.exitCode = 1)
else oneShot().catch(() => { process.exitCode = 1 })
