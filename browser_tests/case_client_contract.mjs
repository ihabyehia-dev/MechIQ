// Test the actual browser transport module with synthetic, in-memory Fetch responses.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {test} from 'node:test';

const source = await readFile(new URL('../mechiq/makai_assets/case-client.js', import.meta.url));
const {request, sessionFailure} = await import(`data:text/javascript;base64,${source.toString('base64')}`);
const unreadable = 'The server returned an unreadable response. Please retry.';
const failed = 'Request failed. Please retry.';

function response(t, status, body) {
  t.mock.method(globalThis, 'fetch', async () => new Response(body, {
    status, headers: {'Content-Type': 'application/json'}
  }));
}

test('valid success and recovery responses are preserved', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response('{"session":"synthetic"}'));
  assert.deepEqual(await request('/api/session', {}), {session: 'synthetic'});
  fetch.mock.mockImplementation(async () => new Response(
    '{"error":"Expired","code":"session_expired","recoverable":true}', {status: 410}));
  await assert.rejects(request('/api/session', {}), error => {
    assert.equal(error.status, 410);
    assert.deepEqual(sessionFailure(error), {code: 'session_expired', recoverable: true, message: 'Expired'});
    return true;
  });
});

for (const body of ['null', '[]', 'true', '42', '"text"', 'not JSON']) {
  test(`non-object success is rejected: ${body}`, async t => {
    response(t, 200, body);
    await assert.rejects(request('/api/session', {}), {name: 'Error', message: unreadable});
  });
}

for (const body of ['null', '[]', 'true', '42', '"text"']) {
  test(`non-object HTTP error cannot claim recovery: ${body}`, async t => {
    response(t, 410, body);
    await assert.rejects(request('/api/session', {}), error => {
      assert.equal(error.name, 'Error');
      assert.equal(error.message, failed);
      assert.equal(error.status, 410);
      assert.equal(error.code, '');
      assert.equal(error.recoverable, false);
      assert.equal(sessionFailure(error), null);
      return true;
    });
  });
}

test('timeout and user cancellation during body read retain their reasons', async t => {
  // Simulate headers arriving before the body completes, without network access.
  let bodyStarted = () => {};
  t.mock.method(globalThis, 'fetch', async (_, {signal}) => ({ok: true, json: () =>
    new Promise((resolve, reject) => {
      bodyStarted();
      if (signal.aborted) reject(signal.reason);
      else signal.addEventListener('abort', () => reject(signal.reason), {once: true});
    })}));
  await assert.rejects(request('/api/session', {}, 20), {name: 'TimeoutError'});
  const controller = new AbortController();
  const started = new Promise(resolve => {bodyStarted = resolve;});
  const pending = request('/api/session', {}, 1000, controller.signal);
  await started;
  controller.abort();
  await assert.rejects(pending, {name: 'AbortError'});
});
