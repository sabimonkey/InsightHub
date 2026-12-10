import { chromium } from 'playwright'
import fs from 'node:fs'
import path from 'node:path'

const baseURL = process.env.UX_VISUAL_BASE_URL ?? 'http://127.0.0.1:5174'
const outDir = path.join(process.cwd(), 'test-results', 'ux-visual')
fs.mkdirSync(outDir, { recursive: true })

const browser = await chromium.launch()
const page = await browser.newPage()

async function shot(name, width, height, url) {
  await page.setViewportSize({ width, height })
  await page.goto(url)
  await page.waitForTimeout(400)
  await page.screenshot({ path: path.join(outDir, name), fullPage: true })
}

await shot('collection-1920.png', 1920, 1080, `${baseURL}/`)
await shot('library-1920.png', 1920, 1080, `${baseURL}/?view=library`)
await shot('collection-1366.png', 1366, 768, `${baseURL}/`)
await shot('collection-narrow.png', 390, 844, `${baseURL}/`)
await shot('settings-overview-1920.png', 1920, 1080, `${baseURL}/?view=settings`)
await page.setViewportSize({ width: 1920, height: 1080 })
await page.goto(`${baseURL}/?view=settings`)
await page.locator('button.settings-nav-item', { hasText: 'AI 模型' }).click()
await page.screenshot({ path: path.join(outDir, 'settings-models-1920.png'), fullPage: true })
await page.locator('button.settings-nav-item', { hasText: '工作流路由' }).click()
await page.screenshot({ path: path.join(outDir, 'settings-routes-1920.png'), fullPage: true })
await shot('settings-narrow.png', 390, 844, `${baseURL}/?view=settings`)

await browser.close()
console.log(`UX visual screenshots written to ${outDir}`)
