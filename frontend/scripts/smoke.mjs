import { chromium } from 'playwright'
import assert from 'node:assert/strict'

const browser = await chromium.launch()
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, reducedMotion: 'reduce' })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('http://127.0.0.1:5173/login')
  await page.locator('input[type="text"]').fill(process.env.CI_ADMIN_USERNAME)
  await page.locator('input[type="password"]').fill(process.env.CI_ADMIN_PASSWORD)
  await page.locator('.login-button').click()
  await page.waitForURL('**/dashboard')
  await page.locator('.stat-strip').waitFor()
  for (const path of ['/users', '/testcases', '/testplans', '/apitest']) {
    await page.goto('http://127.0.0.1:5173' + path)
    await page.locator('.workspace-content > *').first().waitFor()
  }
  await page.goto('http://127.0.0.1:5173/users')
  await page.getByRole('button', { name: '新增用户', exact: true }).click()
  await page.locator('.el-dialog').waitFor()
  await page.keyboard.press('Escape')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: '切换导航' }).click()
  await page.locator('.workspace-nav').getByText('仪表盘', { exact: true }).click()
  await page.waitForURL('**/dashboard')
  assert.equal(await page.locator('.workspace-nav').isVisible(), false)
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false)
  assert.deepEqual(errors, [])
  console.log('登录、页面直达、弹窗与移动导航验证通过')
} finally {
  await browser.close()
}
