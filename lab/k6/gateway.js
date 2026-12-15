import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

const instances = new Counter('campus_backend_responses');
const ok = new Counter('campus_success');
const pacing = Number(__ENV.THINK_SECONDS || '0.15');
export const options = {
  vus: Number(__ENV.VUS || 6), duration: __ENV.DURATION || '30s',
  summaryTrendStats: ['avg', 'p(95)', 'p(99)'],
  thresholds: { http_req_failed: ['rate<0.01'], checks: ['rate>0.99'] },
};
export default function () {
  const result = http.get(__ENV.BASE + '/api/board', {tags:{policy:__ENV.POLICY}});
  const node = result.headers['X-App-Instance'];
  check(result, {'served by backend': r => r.status === 200 && !!node});
  instances.add(1, {node:node || 'unavailable'});
  ok.add(result.status===200?1:0);
  sleep(pacing);
}
export function handleSummary(data) {
  const m = data.metrics;
  const report = { policy:__ENV.POLICY, requests:m.http_reqs.values.count,
    requestsPerSecond:m.http_reqs.values.rate, successfulQps:m.campus_success.values.rate, thinkSeconds:pacing, p99_ms:m.http_req_duration.values['p(99)'],
    failureRate:m.http_req_failed.values.rate, vus:options.vus, duration:options.duration };
  return {[__ENV.REPORT]:JSON.stringify(report,null,2),stdout:JSON.stringify(report)+'\n'};
}
