import http from 'k6/http';
import { check } from 'k6';

const baseUrl = (__ENV.BASE_URL || 'http://host.docker.internal:8080').replace(/\/$/, '');
const profile = __ENV.PROFILE || 'smoke';
const burstTarget = Math.max(1, Number(__ENV.BURST_TARGET_RPS || 800));
const capacityTarget = Math.max(1, Number(__ENV.CAPACITY_RPS || 80));
const capacityHoldSeconds = Math.max(30, Number(__ENV.CAPACITY_HOLD_SECONDS || 90));

if (!/^http:\/\/(host\.docker\.internal|localhost|127\.0\.0\.1)(:\d+)?$/.test(baseUrl)) {
  throw new Error('This local profile only permits localhost targets.');
}

const smokeStages = [
  { target: 5, duration: '15s' },
  { target: 20, duration: '30s' },
  { target: 0, duration: '15s' },
];

const burstStages = [
  { target: Math.max(25, Math.round(burstTarget * 0.125)), duration: '20s' },
  { target: Math.max(50, Math.round(burstTarget * 0.3125)), duration: '30s' },
  { target: Math.max(100, Math.round(burstTarget * 0.625)), duration: '40s' },
  { target: burstTarget, duration: '40s' },
  { target: 0, duration: '20s' },
];

const capacityStages = [
  { target: capacityTarget, duration: '15s' },
  { target: capacityTarget, duration: `${capacityHoldSeconds}s` },
  { target: 0, duration: '15s' },
];

const isBurst = profile === 'burst';
const isCapacity = profile === 'capacity';
const preAllocatedVUs = isBurst
  ? 100
  : isCapacity
    ? Math.max(30, Math.ceil(capacityTarget * 2))
    : 30;
const maxVUs = isBurst
  ? 800
  : isCapacity
    ? Math.max(100, Math.ceil(capacityTarget * 6))
    : 100;
const stages = isBurst ? burstStages : isCapacity ? capacityStages : smokeStages;

export const options = {
  discardResponseBodies: true,
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  scenarios: {
    local_health: {
      executor: 'ramping-arrival-rate',
      startRate: 1,
      timeUnit: '1s',
      preAllocatedVUs,
      maxVUs,
      gracefulStop: '20s',
      stages,
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<800', 'p(99)<1500'],
    checks: ['rate>0.99'],
  },
};

export default function () {
  const response = http.get(`${baseUrl}/health/live`, {
    tags: { endpoint: 'health_live' },
  });
  check(response, {
    'health_live returns 200': (res) => res.status === 200,
  });
}
