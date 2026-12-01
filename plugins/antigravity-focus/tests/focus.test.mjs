import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import path from 'node:path'
import os from 'node:os'
import plugin from '../index.js'

async function fixture(storage = new Map(), messages = {}) {
  const tools = {}, hooks = {}
  const toolHooks = {}
  const ctx = {
    storage: { get: async k => storage.get(k), set: async (k, v) => { storage.set(k, structuredClone(v)) } },
    tool: {
      transform: async fn => fn({
        namespace() {},
        add(t) {
          const name = t.options?.namespace ? `${t.options.namespace}_${t.name}` : t.name
          tools[name] = t
        }
      }),
      hook: async (name, fn) => { toolHooks[name] = fn },
    },
    session: { context: async ({ sessionID }) => messages[sessionID] || [], hook: async (name, fn) => { hooks[name] = fn } },
  }
  await plugin.setup(ctx)
  const call = (name, input, sessionID = 'A', agent = 'antigravity-focus') => tools[name].execute(input, { sessionID, agent })
  return { tools, hooks, toolHooks, call, storage }
}

test('full workflow keeps goal across stages and correction, with evidence', async () => {
  const f = await fixture()
  await f.call('focus_update_focus', { goal: 'Source → combine → database', acceptance: 'Cards stored in DB', focus: 'Read source' })
  await f.call('focus_update_steps', { steps: [ { title: 'Read source', status: 'done', evidence: 'JSON retrieved' }, { title: 'Run combine', status: 'in_progress', evidence: '' } ] })
  await f.call('focus_update_focus', { focus: 'Run combine', evidence: 'JSON retrieved' })
  let state = f.storage.get('session/A')
  assert.equal(state.goal, 'Source → combine → database')
  assert.equal(state.steps[0].evidence, 'JSON retrieved')
  await f.call('focus_update_focus', { goal: 'Find cause only', focus: 'Inspect logs', blocker: '' })
  await f.call('focus_update_steps', { steps: [{ title: 'Inspect logs', status: 'in_progress', evidence: '' }] })
  state = f.storage.get('session/A')
  assert.equal(state.goal, 'Find cause only')
  assert.equal(state.steps.length, 1)
  assert.equal(state.steps[0].title, 'Inspect logs')
  await assert.rejects(f.call('focus_update_steps', { steps: [{ title: 'Publish', status: 'done', evidence: '' }] }), /done needs evidence/)
})

test('session and agent isolation, parallel updates, restored context after reload', async () => {
  const f = await fixture()
  await Promise.all([f.call('focus_update_focus', { goal: 'First' }), f.call('focus_update_focus', { focus: 'Step' }), f.call('focus_update_steps', { steps: [] })])
  await f.call('focus_update_focus', { goal: 'Second' }, 'B')
  assert.equal(f.storage.get('session/A').goal, 'First')
  assert.equal(f.storage.get('session/A').focus, 'Step')
  await assert.rejects(f.call('focus_update_focus', { goal: 'stolen' }, 'A', 'chati'), /only available/)
  const reloaded = await fixture(f.storage)
  for (const hook of ['context', 'compaction']) {
    const ev = { sessionID: 'A', agent: 'antigravity-focus', system: [], tools: {} }
    await reloaded.hooks[hook](ev)
    assert.match(ev.system[0].text, /First/)
    assert.doesNotMatch(ev.system[0].text, /Second/)
  }
  const other = { sessionID: 'A', agent: 'chati', system: [], tools: { focus_update_focus: {}, focus_update_steps: {}, read: {} } }
  await reloaded.hooks.context(other)
  assert.deepEqual(Object.keys(other.tools), ['read'])
  assert.deepEqual(other.system, [])
})

test('rejects invalid input and maintains previous state', async () => {
  const f = await fixture()
  await f.call('focus_update_focus', { goal: 'A' })
  await assert.rejects(f.call('focus_update_focus', { focus: 'x'.repeat(2001) }), /Invalid/)
  await assert.rejects(f.call('focus_update_focus', { nope: 'x' }), /valid focus/)
  await assert.rejects(f.call('focus_update_steps', { steps: [{ title: 'x', status: 'done' }] }), /Invalid evidence/)
  assert.equal(f.storage.get('session/A').goal, 'A')
})

test('earlier checkpoints survive compaction and a repeated stall raises a signal', async () => {
  const f = await fixture()
  await f.call('focus_update_focus', {goal: 'Cards in DB'})
  for (let i = 1; i <= 9; i++) await f.call('focus_record_checkpoint', {kind: 'note', summary: 'Decision ' + i})
  await f.call('focus_record_checkpoint', {kind: 'stalled', summary: 'First approach'})
  await f.call('focus_record_checkpoint', {kind: 'note', summary: 'New evidence'})
  const res = JSON.parse((await f.call('focus_record_checkpoint', {kind: 'stalled', summary: 'Second approach'})).content)
  assert.match(res.warning, /ВНИМАНИЕ: Уже 2 попытки/)
  const g = await fixture(f.storage)
  const ev = {sessionID: 'A', agent: 'antigravity-focus', system: []}
  await g.hooks.compaction(ev)
  assert.match(ev.system[0].text, /предложи пользователю выбор/)
  const page = async (input, session) => JSON.parse((await g.call('focus_read_route', input, session)).content)
  assert.equal((await page({})).entries[0].summary, 'Decision 1')
  assert.equal((await page({})).next, 9)
  assert.equal((await page({start: 9})).entries.at(-1).summary, 'Second approach')
  assert.equal((await page({}, 'B')).entries.length, 0)
  await g.call('focus_record_checkpoint', {kind: 'advanced', summary: 'Cards verified'})
  assert.equal(g.storage.get('session/A').route.stalled, 0)
})

test('recovers earlier user words only from the active session', async () => {
  const f = await fixture(new Map(), { A: [{type: 'user', id: 'old', text: 'Keep the raw JSON'}, {type: 'assistant', text: 'Ignore JSON'}], B: [{type: 'user', text: 'Another JSON'}] })
  const result = JSON.parse((await f.call('focus_find_user_words', {phrase: 'json'})).content)
  assert.deepEqual(result.matches, [{id: 'old', excerpt: 'Keep the raw JSON'}])
})

test('strict_edit validates exact target match and enforces verification before done', async () => {
  const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'strict-edit-test-'))
  const testFile = path.join(tmpDir, 'sample.txt')
  await fs.writeFile(testFile, 'hello alpha\nhello beta\nhello alpha\n', 'utf8')

  const f = await fixture()
  // 1. Ошибка при дубликате
  await assert.rejects(
    f.call('strict_edit', { path: testFile, target: 'hello alpha', replacement: 'hello gamma' }),
    /occurs 2 times/
  )

  // 2. Ошибка при отсутствии
  await assert.rejects(
    f.call('strict_edit', { path: testFile, target: 'not found', replacement: 'xyz' }),
    /not found/
  )

  // 3. Успешная уникальная замена
  const res = await f.call('strict_edit', { path: testFile, target: 'hello beta', replacement: 'hello world' })
  assert.match(res.content, /Successfully updated/)
  const updatedContent = await fs.readFile(testFile, 'utf8')
  assert.equal(updatedContent, 'hello alpha\nhello world\nhello alpha\n')

  // 4. Проверка dirty-гейта: попытка закрыть шаг сразу после правки блокируется
  await assert.rejects(
    f.call('focus_update_steps', { steps: [{ title: 'Code change', status: 'done', evidence: 'looks good' }] }),
    /Код был изменён после последнего теста/
  )

  // 5. Имитируем прогон теста через bash в tool.hook
  await f.toolHooks['execute.after']({
    agent: 'antigravity-focus',
    sessionID: 'A',
    tool: 'bash',
    status: 'completed',
    result: { content: 'test passed: 100%' }
  })

  // 6. Теперь шаг успешно отмечается done
  await f.call('focus_update_steps', { steps: [{ title: 'Code change', status: 'done', evidence: 'test passed: 100%' }] })
  const state = f.storage.get('session/A')
  assert.equal(state.steps[0].status, 'done')

  // 7. Проверка обрезки гигантского вывода (>12KB)
  const hugeLines = Array.from({ length: 150 }, (_, i) => `log line ${i}: ${'x'.repeat(100)}`).join('\n')
  const hookEvent = {
    agent: 'antigravity-focus',
    sessionID: 'A',
    tool: 'bash',
    status: 'completed',
    result: { content: hugeLines }
  }
  await f.toolHooks['execute.after'](hookEvent)
  assert.match(hookEvent.result.content, /ВНИМАНИЕ: вывод обрезан плагином antigravity-focus/)

  await fs.rm(tmpDir, { recursive: true, force: true })
})

test('write_new_file creates files, prevents accidental overwrite, and marks dirty', async () => {
  const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'write-file-test-'))
  const newFilePath = path.join(tmpDir, 'nested', 'deep', 'hello.txt')

  const f = await fixture()

  // 1. Создание нового файла с авто-созданием родительских папок
  const createRes = await f.call('write_new_file', { path: newFilePath, content: 'initial content' })
  assert.match(createRes.content, /Successfully created/)
  assert.equal(await fs.readFile(newFilePath, 'utf8'), 'initial content')

  // 2. Попытка перезаписать без overwrite: true выбрасывает ошибку
  await assert.rejects(
    f.call('write_new_file', { path: newFilePath, content: 'overwrite content' }),
    /already exists.*Use overwrite: true/
  )

  // 3. Успешная перезапись с overwrite: true
  const overwriteRes = await f.call('write_new_file', { path: newFilePath, content: 'updated content', overwrite: true })
  assert.match(overwriteRes.content, /Successfully overwrote/)
  assert.equal(await fs.readFile(newFilePath, 'utf8'), 'updated content')

  // 4. Проверка dirty-гейта после write_new_file
  await assert.rejects(
    f.call('focus_update_steps', { steps: [{ title: 'Add new file', status: 'done', evidence: 'created' }] }),
    /Код был изменён после последнего теста/
  )

  // 5. Тестирование статуса skipped в update_steps
  await f.toolHooks['execute.after']({
    agent: 'antigravity-focus',
    sessionID: 'A',
    tool: 'bash',
    status: 'completed',
    result: { content: 'ok' }
  })
  await f.call('focus_update_steps', {
    steps: [
      { title: 'Add new file', status: 'done', evidence: 'tests pass' },
      { title: 'Optional step', status: 'skipped', evidence: 'not needed' }
    ]
  })
  const state = f.storage.get('session/A')
  assert.equal(state.steps[1].status, 'skipped')

  await fs.rm(tmpDir, { recursive: true, force: true })
})

test('consecutive read/grep/glob calls trigger subagent hint and reset on task', async () => {
  const f = await fixture()

  for (let i = 1; i <= 3; i++) {
    const ev = { agent: 'antigravity-focus', sessionID: 'A', tool: 'read', status: 'completed', result: { content: 'file content' } }
    await f.toolHooks['execute.after'](ev)
    assert.doesNotMatch(ev.result.content, /Подсказка antigravity-focus/)
  }

  const ev4 = { agent: 'antigravity-focus', sessionID: 'A', tool: 'grep', status: 'completed', result: { content: 'matches' } }
  await f.toolHooks['execute.after'](ev4)
  assert.match(ev4.result.content, /уже 4 вызова\(ов\) read\/grep\/glob подряд/)

  await f.toolHooks['execute.after']({ agent: 'antigravity-focus', sessionID: 'A', tool: 'task', status: 'completed', result: { content: 'summary' } })
  assert.equal(f.storage.get('session/A').consecutiveReads, 0)
})

