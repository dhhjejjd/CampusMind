/* Run with node ui/tests/blindProfile321.cjs. Bundle the production profile loader with browser stubs. */
const assert = require('node:assert/strict')
const fs = require('node:fs')
const esbuild = require('esbuild')

const source = esbuild.buildSync({
  entryPoints: ['ui/src/campusProfile.ts'],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  write: false,
})
const loaded = { exports: {} }
new Function('module', 'exports', source.outputFiles[0].text)(loaded, loaded.exports)

global.window = {
  location: { search: '' },
  localStorage: { getItem: () => null },
}
global.document = {
  documentElement: { dataset: {} },
  title: '',
}

const config = JSON.parse(fs.readFileSync('src/main/webapp/assets/campus-profile.json', 'utf8'))
let response = config
global.fetch = async () => ({ ok: true, json: async () => response })

async function main() {
  await loaded.exports.loadCampusProfile()
  assert.equal(loaded.exports.profileName(), 'standard')

  response = {
    schemaVersion: 1,
    default: 'blind-review',
    profiles: { 'blind-review': config.profiles['blind-review'] },
  }
  await loaded.exports.loadCampusProfile()
  assert.equal(loaded.exports.profileName(), 'blind-review')
  assert.equal(loaded.exports.campusLabel(), '示范校园')
  assert.equal(loaded.exports.brandName(), 'CampusMind')
  assert.equal(document.title, 'CampusMind · 匿名评审演示')

  window.location.search = '?profile=standard'
  await loaded.exports.loadCampusProfile()
  assert.equal(loaded.exports.profileName(), 'standard')
  console.log('PASS blind profile config default, explicit override and neutral copy')
}

main().catch(error => {
  console.error(error)
  process.exitCode = 1
})
