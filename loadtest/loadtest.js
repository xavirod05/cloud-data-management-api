// k6 load test for the CSV CRUD API.
// Run: k6 run -e BASE_URL=https://<api-id>.execute-api.us-east-2.amazonaws.com loadtest/loadtest.js
//
// Traffic ramps in steps (25 -> 50 -> 100 -> 150 iterations/sec), holding each
// step for 60s so each one can be measured on its own.
// Mix per iteration: 70% read one entry, 10% list all entries,
// 20% write cycle (create -> update -> delete its own "loadtest-" entry).
import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL;
const READ_IDS = (__ENV.READ_IDS || '1,3,4').split(',');
const JSON_HEADERS = { 'Content-Type': 'application/json' };

export const options = {
  scenarios: {
    ramp: {
      executor: 'ramping-arrival-rate',
      startRate: 5,
      timeUnit: '1s',
      preAllocatedVUs: 50,
      maxVUs: 400,
      stages: [
        { target: 25, duration: '30s' },
        { target: 25, duration: '60s' },
        { target: 50, duration: '30s' },
        { target: 50, duration: '60s' },
        { target: 100, duration: '30s' },
        { target: 100, duration: '60s' },
        { target: 150, duration: '30s' },
        { target: 150, duration: '60s' },
      ],
    },
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

function readOne() {
  const id = READ_IDS[Math.floor(Math.random() * READ_IDS.length)];
  const res = http.get(`${BASE_URL}/entries/${id}`, { tags: { name: 'GET /entries/:id' } });
  check(res, { 'read 200': (r) => r.status === 200 });
}

function listAll() {
  const res = http.get(`${BASE_URL}/entries`, { tags: { name: 'GET /entries' } });
  check(res, { 'list 200': (r) => r.status === 200 });
}

function writeCycle() {
  const created = http.post(
    `${BASE_URL}/entries`,
    JSON.stringify({ name: `loadtest-${__VU}-${__ITER}`, status: 'open' }),
    { headers: JSON_HEADERS, tags: { name: 'POST /entries' } },
  );
  if (!check(created, { 'create 201': (r) => r.status === 201 })) return;
  const id = created.json('id');

  const updated = http.put(
    `${BASE_URL}/entries/${id}`,
    JSON.stringify({ status: 'closed' }),
    { headers: JSON_HEADERS, tags: { name: 'PUT /entries/:id' } },
  );
  check(updated, { 'update 200': (r) => r.status === 200 });

  const deleted = http.del(`${BASE_URL}/entries/${id}`, null, { tags: { name: 'DELETE /entries/:id' } });
  check(deleted, { 'delete 200': (r) => r.status === 200 });
}

export default function () {
  const roll = Math.random();
  if (roll < 0.7) readOne();
  else if (roll < 0.8) listAll();
  else writeCycle();
}
