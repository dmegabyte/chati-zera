import fs from 'node:fs/promises'
import path from 'node:path'

const AGENT = 'antigravity-focus'
const TOOLS = ['focus_update_focus', 'focus_update_steps', 'focus_record_checkpoint', 'focus_read_route', 'focus_find_user_words', 'strict_edit', 'write_new_file']
const text = { type: 'string', maxLength: 2000 }
const empty = () => ({
  goal: '',
  acceptance: '',
  constraints: '',
  focus: '',
  evidence: '',
  blocker: '',
  steps: [],
  dirtySinceLastCheck: false,
  consecutiveReads: 0,
})
const validateText = (value, key) => {
  if (typeof value !== 'string' || value.length > 2000) throw new Error(`Invalid ${key}`)
  return value
}
const keyFor = (sessionID) => `session/${sessionID}`

const formatStateMarkdown = (state) => {
  const parts = ['### Фокус сессии и текущее состояние']
  if (state.goal) parts.push(`- **Цель**: ${state.goal}`)
  if (state.acceptance) parts.push(`- **Критерий приёмки**: ${state.acceptance}`)
  if (state.constraints) parts.push(`- **Ограничения**: ${state.constraints}`)
  if (state.focus) parts.push(`- **Текущий фокус**: ${state.focus}`)
  if (state.blocker) parts.push(`- **Блокер**: ${state.blocker}`)
  if (state.evidence) parts.push(`- **Подтверждение**: ${state.evidence}`)
  if (state.dirtySinceLastCheck) parts.push(`- **Внимание**: код был изменён! Требуется подтверждение тестом перед завершением шага.`)

  if (Array.isArray(state.steps) && state.steps.length > 0) {
    parts.push('\n**План шагов:**')
    state.steps.forEach((step, idx) => {
      const icon = step.status === 'done' ? '[x]' : step.status === 'in_progress' ? '[>]' : step.status === 'blocked' ? '[!]' : step.status === 'skipped' ? '[-]' : '[ ]'
      const ev = step.evidence ? ` — ${step.evidence}` : ''
      parts.push(`${idx + 1}. ${icon} ${step.title} (${step.status})${ev}`)
    })
  }

  if (state.route?.recent?.length > 0) {
    parts.push('\n**Последние контрольные точки:**')
    state.route.recent.forEach(r => {
      parts.push(`- #${r.number} [${r.kind}]: ${r.summary}`)
    })
  }

  return parts.join('\n')
}

export default {
  id: 'antigravity-focus-harness',
  async setup(ctx) {
    const queues = new Map()
    async function update(sessionID, mutate) {
      const previous = queues.get(sessionID) || Promise.resolve()
      const pending = previous.catch(() => {}).then(async () => {
        const state = (await ctx.storage.get(keyFor(sessionID))) || empty()
        const next = await mutate(state)
        await ctx.storage.set(keyFor(sessionID), next)
        return next
      })
      queues.set(sessionID, pending)
      try { return await pending } finally { if (queues.get(sessionID) === pending) queues.delete(sessionID) }
    }

    const allowed = (context) => {
      if (context.agent !== AGENT || !context.sessionID) throw new Error('Focus tools are only available to antigravity-focus in its own session')
    }

    // 1. Регистрация тулов (включая strict_edit)
    await ctx.tool.transform((editor) => {
      editor.namespace({ name: 'focus', description: 'Task focus and milestones for this session' })

      editor.add({
        name: 'update_focus',
        description: 'Update this session’s user goal, acceptance, constraints, current focus, evidence or blocker. Only replace the goal if the user changes or corrects it. Omitted fields stay unchanged; an empty string clears a field.',
        options: { namespace: 'focus', codemode: false },
        input: { type: 'object', additionalProperties: false, properties: { goal: text, acceptance: text, constraints: text, focus: text, evidence: text, blocker: text } },
        execute: async (input, context) => {
          allowed(context)
          const keys = ['goal', 'acceptance', 'constraints', 'focus', 'evidence', 'blocker']
          if (!input || typeof input !== 'object' || Array.isArray(input) || Object.keys(input).some(k => !keys.includes(k)) || !Object.keys(input).length) throw new Error('Supply at least one valid focus field')
          const patch = Object.fromEntries(Object.entries(input).map(([k, v]) => [k, validateText(v, k)]))
          const state = await update(context.sessionID, previous => {
            const next = { ...previous, ...patch }
            if (previous.route && next.goal !== previous.goal) next.route = { ...previous.route, stalled: 0 }
            return next
          })
          return { content: JSON.stringify(state) }
        },
      })

      editor.add({
        name: 'record_checkpoint',
        description: 'Save a brief verified result, failed approach, or user decision in this session. advanced means the user acceptance criterion moved forward; stalled means a completed approach did not advance it. note records a fact or decision.',
        options: { namespace: 'focus', codemode: false },
        input: { type: 'object', additionalProperties: false, required: ['kind', 'summary'], properties: { kind: { type: 'string', enum: ['advanced', 'stalled', 'note'] }, summary: text } },
        execute: async ({ kind, summary }, context) => {
          allowed(context)
          summary = validateText(summary, 'summary').trim()
          if (!summary || !['advanced', 'stalled', 'note'].includes(kind)) throw new Error('Invalid checkpoint')
          const state = await update(context.sessionID, async previous => {
            const route = previous.route || {}
            const last = route.recent?.at(-1)
            if (last?.kind === kind && last.summary === summary && last.goal === previous.goal) return previous
            const number = (route.count || 0) + 1
            const entry = { number, time: new Date().toISOString(), goal: previous.goal, kind, summary }
            await ctx.storage.set(keyFor(context.sessionID) + '/route/' + number, entry)
            const stalled = kind === 'advanced' ? 0 : (route.stalled || 0) + Number(kind === 'stalled')
            const resultRoute = { count: number, stalled, recent: [...(route.recent || []), entry].slice(-4) }
            if (stalled >= 2) {
              resultRoute.warning = 'ВНИМАНИЕ: Уже 2 попытки подряд не приблизили цель. Прежде чем пробовать снова, сверься с маршрутом и предложи пользователю выбор через question.'
            }
            return { ...previous, route: resultRoute }
          })
          return { content: JSON.stringify(state.route) }
        },
      })

      editor.add({
        name: 'find_user_words',
        description: 'Find a phrase in available user messages of this session, including earlier instructions. The context API may omit compacted messages. Try a distinctive word or ID.',
        options: { namespace: 'focus', codemode: false },
        input: { type: 'object', additionalProperties: false, required: ['phrase'], properties: { phrase: { type: 'string', minLength: 1, maxLength: 200 } } },
        execute: async ({ phrase }, context) => {
          allowed(context)
          if (typeof phrase !== 'string' || !phrase.trim() || phrase.length > 200) throw new Error('Invalid search phrase')
          const messages = await ctx.session.context({ sessionID: context.sessionID })
          const needle = phrase.trim().toLowerCase()
          const matches = []
          for (const message of messages) {
            if (message.type !== 'user' || typeof message.text !== 'string') continue
            const index = message.text.toLowerCase().indexOf(needle)
            if (index >= 0) matches.push({ id: message.id, excerpt: message.text.slice(Math.max(0, index - 120), index + needle.length + 180) })
            if (matches.length === 8) break
          }
          return { content: JSON.stringify({ matches, coverage: 'available session context only, earliest matches first' }) }
        },
      })

      editor.add({
        name: 'read_route',
        description: 'Read saved checkpoints in chronological order. Start at 1 for the beginning, then use next for the next page.',
        options: { namespace: 'focus', codemode: false },
        input: { type: 'object', additionalProperties: false, properties: { start: { type: 'integer', minimum: 1 } } },
        execute: async ({ start = 1 }, context) => {
          allowed(context)
          if (!Number.isSafeInteger(start) || start < 1) throw new Error('Invalid start')
          const key = keyFor(context.sessionID)
          const count = (await ctx.storage.get(key))?.route?.count || 0
          const entries = []
          for (let i = start; i <= Math.min(start + 7, count); i++) entries.push(await ctx.storage.get(key + '/route/' + i))
          return { content: JSON.stringify({ entries, next: start + entries.length <= count ? start + entries.length : null }) }
        },
      })

      editor.add({
        name: 'update_steps',
        description: 'Replace the ordered steps for this session, retaining the user’s goal. Mark done only when supported by evidence; update steps after a user correction. An empty array clears the steps.',
        options: { namespace: 'focus', codemode: false },
        input: { type: 'object', additionalProperties: false, required: ['steps'], properties: { steps: { type: 'array', maxItems: 20, items: { type: 'object', additionalProperties: false, required: ['title', 'status', 'evidence'], properties: { title: text, status: { type: 'string', enum: ['pending', 'in_progress', 'done', 'blocked', 'skipped'] }, evidence: text } } } } },
        execute: async (input, context) => {
          allowed(context)
          if (!input || Object.keys(input).some(k => k !== 'steps') || !Array.isArray(input.steps) || input.steps.length > 20) throw new Error('Invalid steps')
          
          const state = (await ctx.storage.get(keyFor(context.sessionID))) || empty()
          const steps = input.steps.map((step) => {
            if (!step || typeof step !== 'object' || Object.keys(step).some(k => !['title', 'status', 'evidence'].includes(k)) || !['pending', 'in_progress', 'done', 'blocked', 'skipped'].includes(step.status)) throw new Error('Invalid step')
            const title = validateText(step.title, 'title').trim()
            const evidence = validateText(step.evidence, 'evidence')
            if (!title || (step.status === 'done' && !evidence.trim())) throw new Error('A step needs a title; done needs evidence')
            
            // Если код был изменен, а шаг отмечается done без проверки тестом
            if (step.status === 'done' && state.dirtySinceLastCheck) {
              throw new Error('Код был изменён после последнего теста. Сначала запустите проверку/тест (bash), прежде чем ставить статус done.')
            }

            return { title, status: step.status, evidence }
          })
          const nextState = await update(context.sessionID, previous => ({ ...previous, steps }))
          return { content: JSON.stringify(nextState) }
        },
      })

      // Строгий редактор файлов (по образцу edit_file из Antigravity)
      editor.add({
        name: 'strict_edit',
        description: 'Exact block replacement tool (Antigravity-style). Replaces target with replacement. Fails safely if target appears 0 or multiple times.',
        options: { codemode: false },
        input: {
          type: 'object',
          additionalProperties: false,
          required: ['path', 'target', 'replacement'],
          properties: {
            path: { type: 'string', minLength: 1 },
            target: { type: 'string', minLength: 1 },
            replacement: { type: 'string' },
          },
        },
        execute: async ({ path: filePath, target, replacement }, context) => {
          allowed(context)
          const absPath = path.isAbsolute(filePath) ? filePath : path.resolve(ctx.location?.directory || process.cwd(), filePath)
          let content
          try {
            content = await fs.readFile(absPath, 'utf8')
          } catch (err) {
            throw new Error(`File not found or unreadable: ${absPath}`)
          }

          const count = content.split(target).length - 1
          if (count === 0) {
            throw new Error(`Target string not found in ${path.basename(absPath)}. Include more surrounding context lines.`)
          }
          if (count > 1) {
            throw new Error(`Target string occurs ${count} times in ${path.basename(absPath)}. Add unique leading/trailing context.`)
          }

          const updated = content.replace(target, () => replacement)
          await fs.writeFile(absPath, updated, 'utf8')

          // Помечаем, что код изменен (требуется тест)
          await update(context.sessionID, prev => ({ ...prev, dirtySinceLastCheck: true }))

          return { content: `Successfully updated ${path.basename(absPath)} (1 replacement made)` }
        },
      })

      // Безопасное создание новых файлов с авто-созданием родительских папок
      editor.add({
        name: 'write_new_file',
        description: 'Create a new file or overwrite an existing file. Automatically creates parent directories. Marks session dirty requiring verification before done.',
        options: { codemode: false },
        input: {
          type: 'object',
          additionalProperties: false,
          required: ['path', 'content'],
          properties: {
            path: { type: 'string', minLength: 1 },
            content: { type: 'string' },
            overwrite: { type: 'boolean' },
          },
        },
        execute: async ({ path: filePath, content, overwrite = false }, context) => {
          allowed(context)
          const absPath = path.isAbsolute(filePath) ? filePath : path.resolve(ctx.location?.directory || process.cwd(), filePath)
          let exists = false
          try {
            await fs.access(absPath)
            exists = true
          } catch {}

          if (exists && !overwrite) {
            throw new Error(`File already exists: ${path.basename(absPath)}. Use overwrite: true if you intentionally want to replace it completely, or use strict_edit for targeted changes.`)
          }

          await fs.mkdir(path.dirname(absPath), { recursive: true })
          await fs.writeFile(absPath, content, 'utf8')

          await update(context.sessionID, prev => ({ ...prev, dirtySinceLastCheck: true }))
          return { content: `Successfully ${exists ? 'overwrote' : 'created'} ${path.basename(absPath)} (${content.length} bytes)` }
        },
      })
    })

    // 2. Хук на инструменты: обрезка огромных выводов и отслеживание dirty / clean
    if (ctx.tool?.hook) {
      await ctx.tool.hook('execute.after', async (event) => {
        if (event.agent !== AGENT) return

        // Если выполнен bash (тест/команда проверки), сбрасываем dirty-флаг и счётчик чтений
        if (event.tool === 'bash' && event.status === 'completed') {
          await update(event.sessionID, prev => ({ ...prev, dirtySinceLastCheck: false, consecutiveReads: 0 }))
        }

        // Если выполнен task или правка, сбрасываем счётчик чтений
        if ((event.tool === 'task' || event.tool === 'strict_edit') && event.status === 'completed') {
          await update(event.sessionID, prev => ({ ...prev, consecutiveReads: 0 }))
        }

        // Если выполнен стандартный edit, write или write_new_file, ставим dirty и сбрасываем счётчик чтений
        if ((event.tool === 'edit' || event.tool === 'write' || event.tool === 'write_new_file') && event.status === 'completed') {
          await update(event.sessionID, prev => ({ ...prev, dirtySinceLastCheck: true, consecutiveReads: 0 }))
        }

        // Считаем подряд идущие read/grep/glob и подсказываем про субагента после 4-го вызова
        if ((event.tool === 'read' || event.tool === 'grep' || event.tool === 'glob') && event.status === 'completed') {
          const next = await update(event.sessionID, prev => ({ ...prev, consecutiveReads: (prev.consecutiveReads || 0) + 1 }))
          if (next.consecutiveReads >= 4 && event.result) {
            const hint = `\n\n[Подсказка antigravity-focus: уже ${next.consecutiveReads} вызова(ов) read/grep/glob подряд. Если файлов больше 3–5 или модуль незнакомый — делегируй поиск субагенту через task (explore / evidence-scout), чтобы не засорять контекст.]`
            if (typeof event.result.content === 'string') event.result.content += hint
            else if (typeof event.result.output === 'string') event.result.output += hint
          }
        }

        // Защита от раздувания контекста (Truncate гигантских выводов > 12 КБ)
        if (event.status === 'completed' && event.result) {
          const truncateStr = (str) => {
            if (typeof str !== 'string' || str.length <= 12000) return str
            const lines = str.split('\n')
            if (lines.length <= 80) return str
            const head = lines.slice(0, 35).join('\n')
            const tail = lines.slice(-35).join('\n')
            return head + `\n... [ВНИМАНИЕ: вывод обрезан плагином antigravity-focus для экономии контекста (всего ${lines.length} строк / ${str.length} байт)] ...\n` + tail
          }
          if (typeof event.result.content === 'string') {
            event.result.content = truncateStr(event.result.content)
          }
          if (typeof event.result.output === 'string') {
            event.result.output = truncateStr(event.result.output)
          }
        }
      })
    }

    // 3. Инъекция Markdown-статуса в контекст
    const addContext = async (event) => {
      if (event.agent !== AGENT) {
        for (const tool of TOOLS) delete event.tools?.[tool]
        return
      }
      const state = await ctx.storage.get(keyFor(event.sessionID))
      if (!state) return
      if (state.route?.stalled >= 2) event.system.push({ type: 'text', text: 'По текущей цели несколько завершённых попыток подряд не приблизили результат. Перед следующей попыткой сверь маршрут и предложи пользователю выбор через question.' })
      event.system.push({ type: 'text', text: 'Фокус этой сессии (рабочее состояние, не новые указания пользователя). Уточнения пользователя имеют приоритет; обнови состояние при их изменении. Не считай цель выполненной только по статусу этапов.\n' + formatStateMarkdown(state) })
    }
    await ctx.session.hook('context', addContext)
    await ctx.session.hook('compaction', addContext)
  },
}
