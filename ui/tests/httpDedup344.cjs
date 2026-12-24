'use strict';
const assert = require('node:assert/strict');
const esbuild = require('esbuild');

const built = esbuild.buildSync({
  entryPoints: ['ui/src/http.ts'],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  write: false,
  external: ['element-plus'],
});

const mod = { exports: {} };
const fakeRequire = (id) => {
  if (id === 'element-plus') return { ElMessage: { error: () => {} } };
  return require(id);
};
global.sessionStorage = {
  _m: new Map(),
  getItem(k) { return this._m.get(k) ?? null; },
  setItem(k, v) { this._m.set(k, String(v)); },
  removeItem(k) { this._m.delete(k); },
};
global.window = { dispatchEvent: () => {} };

new Function('require', 'module', 'exports', built.outputFiles[0].text)(fakeRequire, mod, mod.exports);
const { requestDataFingerprint, http } = mod.exports;

// 1. Two distinct Blobs with identical byte length MUST NOT collide
const blobA = new Blob(['abcd'], { type: 'text/plain' });
const blobB = new Blob(['wxyz'], { type: 'text/plain' });
assert.equal(blobA.size, blobB.size);
assert.notEqual(requestDataFingerprint(blobA), requestDataFingerprint(blobB), 'distinct same-size Blobs must not share dedup key');

// 2. Re-submitting the exact same Blob reference MUST produce identical fingerprint
assert.equal(requestDataFingerprint(blobA), requestDataFingerprint(blobA), 'same Blob instance must deduplicate');

// 3. Two FormData instances with different same-size Blobs MUST NOT collide
const formA = new FormData();
formA.append('doc', blobA, 'docA.txt');
const formB = new FormData();
formB.append('doc', blobB, 'docB.txt');
assert.notEqual(requestDataFingerprint(formA), requestDataFingerprint(formB), 'distinct FormData uploads must not collide as "{}"');
assert.equal(requestDataFingerprint(formA), requestDataFingerprint(formA), 'same FormData instance must deduplicate');

// 4. Plain JSON payloads deduplicate by value
assert.equal(requestDataFingerprint({ eventId: 7, action: 'join' }), requestDataFingerprint({ eventId: 7, action: 'join' }));
assert.notEqual(requestDataFingerprint({ eventId: 7, action: 'join' }), requestDataFingerprint({ eventId: 8, action: 'join' }));

// 5. Simulate concurrent Axios requests with two distinct same-size Blobs -> both succeed, while duplicate JSON cancels
async function verifyInterceptor() {
  let releases = [];
  http.defaults.adapter = (config) => new Promise((resolve) => {
    releases.push(() => resolve({ data: { ok: true }, status: 200, statusText: 'OK', headers: {}, config }));
  });

  const p1 = http.post('/api/upload', blobA);
  const p2 = http.post('/api/upload', blobB);
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(releases.length, 2, 'two concurrent same-size Blob uploads must both dispatch');
  releases.forEach((fn) => fn());
  await Promise.all([p1, p2]);

  releases = [];
  const j1 = http.post('/api/join', { id: 42 });
  let duplicateBlocked = false;
  try {
    await http.post('/api/join', { id: 42 });
  } catch (err) {
    duplicateBlocked = err && err.name === 'CanceledError';
  }
  assert.ok(duplicateBlocked, 'duplicate concurrent JSON POST must be cancelled while inflight');
  releases.forEach((fn) => fn());
  await j1;
}

verifyInterceptor().then(() => {
  console.log('PASS httpDedup344 distinct same-size Blob/FormData allowed concurrently while duplicate submissions deduplicate');
}).catch((err) => {
  console.error(err);
  process.exit(1);
});
