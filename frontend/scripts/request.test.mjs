import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'

function interceptors() {
  let success, failure
  const messages = []
  const context = {
    axios: { create: () => ({ interceptors: { request: { use() {} }, response: { use: (a, b) => { success = a; failure = b } } } }) },
    ElMessage: { error: message => messages.push(message) },
    useUserStore: () => ({ clearSession() {} }),
    window: { location: {} },
    console,
  }
  const source = fs.readFileSync(new URL('../src/utils/request.js', import.meta.url), 'utf8').replace(/^import .*$/gm, '').replace('export default request', '')
  vm.runInNewContext(source, context)
  return {success, failure, messages}
}

test('successful empty, raw, paginated and enveloped responses keep their contracts', () => {
  const {success} = interceptors()
  for (const data of [null, '', [], {count:0, results:[]}, {code:200, data:{}}, {hasOwnProperty:'server-field'}]) {
    assert.equal(success({data, config:{}, headers:{}}), data)
  }
})

test('business errors and non-JSON HTTP failures reject without secondary TypeError', async () => {
  const {success, failure, messages} = interceptors()
  await assert.rejects(success({data:{code:400,message:'业务错误'},config:{},headers:{}}), /业务错误/)
  const error = {response:{status:500,data:null}}
  await assert.rejects(failure(error), e => e === error)
  assert.deepEqual(messages, ['业务错误','请求失败'])
})
