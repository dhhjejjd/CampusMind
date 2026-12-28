'use strict'

// The gateway sends a re-encoded grayscale PNG via stdin. Keep both the image and
// text in memory. An explicit local language path disables the CDN default.
const { readFileSync } = require('node:fs')
const { dirname } = require('node:path')
const { createWorker, OEM, PSM } = require('tesseract.js')
const langPath = dirname(require.resolve('@tesseract.js-data/chi_sim/4.0.0/chi_sim.traineddata.gz'))

async function main() {
  const image = readFileSync(0)
  const worker = await createWorker('chi_sim', OEM.LSTM_ONLY, {
    langPath, cacheMethod: 'none', errorHandler: () => process.exit(1)
  })
  try {
    await worker.setParameters({ tessedit_pageseg_mode: PSM.SINGLE_BLOCK })
    const { data } = await worker.recognize(image)
    process.stdout.write(data.text)
  } finally {
    await worker.terminate()
  }
}

main().catch(() => process.exit(1))
