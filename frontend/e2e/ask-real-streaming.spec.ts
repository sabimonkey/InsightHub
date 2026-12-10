import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { expect, test } from '@playwright/test'
import { nav } from './resources'

const OPENKB_QUESTION = '总结我收藏的 OpenKB 资料的核心内容。'
const shots = join(tmpdir(), `insighthub-e2e-${process.pid}`, 'pilot-03c-r1')

test('real USER Ask shows native streaming then validated final', async ({ page }) => {
  mkdirSync(shots, { recursive: true })
  await page.goto('/')
  await nav(page, '问答').click()
  await page.getByLabel('输入问题').fill(OPENKB_QUESTION)
  const createTurn = page.waitForResponse(
    (response) => response.url().includes('/api/ask/sessions/') && response.url().endsWith('/turns') && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '提交问题' }).click()
  const turnResponse = await createTurn
  expect(turnResponse.ok()).toBeTruthy()
  const turnBody = (await turnResponse.json()) as { id: string; session_id: string }
  const turnId = turnBody.id
  const sessionId = turnBody.session_id

  const assistant = page.locator('.ask-bubble-assistant').last()
  await expect
    .poll(
      async () => {
        const phase = await page
          .getByText('正在理解问题…')
          .or(page.getByText('正在检索知识库…'))
          .or(page.getByText('正在生成回答…'))
          .or(page.getByText('正在核对引用与来源…'))
          .first()
          .isVisible()
          .catch(() => false)
        const draft = ((await assistant.innerText()).trim().length > 0)
        return phase || draft
      },
      { timeout: 120_000 },
    )
    .toBe(true)
  const lengths: number[] = []
  const deadline = Date.now() + 240_000
  while (Date.now() < deadline) {
    const text = (await assistant.innerText()).trim()
    if (text && (lengths.length === 0 || text.length > lengths[lengths.length - 1])) {
      lengths.push(text.length)
      await page.screenshot({ path: join(shots, `stream-${lengths.length}.png`), fullPage: true })
    }
    const cited = await page.getByRole('button', { name: '[1]' }).first().isVisible().catch(() => false)
    if (cited && lengths.length >= 2) break
    if (cited && lengths.length >= 1 && text.includes('参考资料')) break
    await page.waitForTimeout(400)
  }

  expect(lengths.length).toBeGreaterThanOrEqual(2)
  expect(lengths[1]).toBeGreaterThan(lengths[0])

  await expect(page.getByRole('button', { name: '[1]' }).first()).toBeVisible({ timeout: 240_000 })
  await expect(page.getByText('参考资料')).toBeVisible({ timeout: 60_000 })
  await page.screenshot({ path: join(shots, 'final.png'), fullPage: true })

  const polled = await page.request.get(`/api/ask/turns/${turnId}`)
  expect(polled.ok()).toBeTruthy()
  const turn = (await polled.json()) as {
    status: string
    answer_markdown: string | null
    citations: unknown[]
    retrieval?: { answer_streaming?: boolean; planner_provider_type?: string }
  }
  expect(['SUCCEEDED', 'PARTIAL']).toContain(turn.status)
  expect(turn.retrieval?.answer_streaming).toBe(true)
  expect(turn.retrieval?.planner_provider_type).toBe('DEEPSEEK')
  expect((turn.citations ?? []).length).toBeGreaterThan(0)

  await page.reload()
  await nav(page, '问答').click()
  const sessionResponse = await page.request.get(`/api/ask/sessions/${sessionId}`)
  expect(sessionResponse.ok()).toBeTruthy()
  const title = OPENKB_QUESTION.slice(0, 20)
  await page.locator('.ask-history-item.active').or(page.locator('.ask-history-item').filter({ hasText: title }).first()).click()
  await expect(page.locator('.ask-bubble-user').getByText(OPENKB_QUESTION).first()).toBeVisible({ timeout: 60_000 })
  await expect(page.getByRole('button', { name: '[1]' }).first()).toBeVisible({ timeout: 60_000 })
  const after = await page.request.get(`/api/ask/turns/${turnId}`)
  const turnAfter = (await after.json()) as { status: string }
  expect(turnAfter.status).not.toMatch(/RUNNING|PENDING/)

  const python = process.env.INSIGHTHUB_PYTHON ?? 'python'
  const backend = process.env.INSIGHTHUB_BACKEND_ROOT ?? join(process.cwd(), '..', 'backend')
  const out = execFileSync(
    python,
    [
      '-c',
      `import uuid; from sqlalchemy import select, func; from app.db.session import get_sessionmaker; from app.models.retrieval import AskTurn; db=get_sessionmaker()(); tid=uuid.UUID('${turnId}'); c=db.scalar(select(func.count()).select_from(AskTurn).where(AskTurn.id==tid)); print(c); db.close()`,
    ],
    { cwd: backend, encoding: 'utf8' },
  )
  expect(out.trim()).toBe('1')
})
