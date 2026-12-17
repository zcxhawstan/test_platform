import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'

const source = fs.readFileSync(new URL('../src/stores/user.js', import.meta.url), 'utf8')
  .replace(/^import .*$/gm, '')
  .replace('export const useUserStore =', 'globalThis.storeDefinition =')

function createStore(status) {
  const values = new Map([['token', 'existing-token'], ['user', '{"username":"tester"}']])
  const events = []
  const context = {
    defineStore: (_, definition) => definition,
    localStorage: { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key) },
    getProfile: async () => { throw status ? { response: { status } } : new Error('offline') },
    logoutApi: async () => { events.push('logout-request') },
    router: { replace: async path => events.push(path) },
  }
  vm.runInNewContext(source, context)
  const definition = context.storeDefinition
  const store = { ...definition.state() }
  for (const [key, action] of Object.entries(definition.actions)) store[key] = action.bind(store)
  return { store, values, events }
}

test('401 clears local state without sending another invalid logout request', async () => {
  const {store, values, events} = createStore(401)
  assert.equal(await store.validateToken(), false)
  assert.equal(store.token, '')
  assert.equal(values.has('token'), false)
  assert.deepEqual(events, ['/login'])
})

test('network and server failures retain the session', async () => {
  for (const status of [undefined, 500]) {
    const {store, values, events} = createStore(status)
    assert.equal(await store.validateToken(), false)
    assert.equal(store.token, 'existing-token')
    assert.equal(values.has('token'), true)
    assert.deepEqual(events, [])
  }
})
