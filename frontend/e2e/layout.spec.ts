import { expect, test } from '@playwright/test'
import { expectNoAxeViolations } from './helpers'

const PAGES = ['/', '/verification', '/drives', '/drives/DRV-026', '/imports', '/reports', '/sign-in']

test('no page scrolls sideways, and each has one h1', async ({ page }) => {
  const errors: string[] = []
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  page.on('pageerror', (e) => errors.push(e.message))
  for (const path of PAGES) {
    await page.goto(path)
    await page.waitForLoadState('networkidle')
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(overflow, `${path} overflows by ${overflow}px`).toBe(0)
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
  }
  expect(errors).toEqual([])
})

test('main pages pass automated accessibility checks', async ({ page }) => {
  for (const path of ['/', '/verification', '/drives/DRV-026', '/reports', '/imports']) {
    await page.goto(path)
    await page.waitForLoadState('networkidle')
    await expectNoAxeViolations(page)
  }
})

test('queue rows keep identity, status and action at every width', async ({ page }) => {
  await page.goto('/verification')
  const row = page.getByRole('row').nth(1)
  await expect(row.getByText(/^SYN26-/)).toBeInViewport()
  await expect(row.getByText(/Overdue review|Pending verification/)).toBeInViewport({ ratio: 1 })
  await expect(row.getByRole('button', { name: /^Open/ })).toBeInViewport({ ratio: 1 })
})

test('keyboard users can skip, navigate, open and close a record', async ({ page, viewport }) => {
  await page.goto('/verification')
  await expect(page.getByRole('row').nth(1)).toBeVisible()
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to content' })
  await expect(skip).toBeFocused()
  await expect(skip).toBeInViewport()
  await page.keyboard.press('Enter')
  await expect(page.locator('#main')).toBeFocused()

  const open = page.getByRole('button', { name: /^Open APP-/ }).first()
  await open.focus()
  await page.keyboard.press('Shift+Tab')
  await page.keyboard.press('Tab')
  await expect(open).toBeFocused()
  expect(await open.evaluate((el) => getComputedStyle(el).outlineStyle)).toBe('solid')
  await page.keyboard.press('Enter')
  const sheet = page.getByRole('dialog')
  await expect(sheet).toBeVisible()
  await expectNoAxeViolations(page)
  for (let i = 0; i < 6; i++) await page.keyboard.press('Tab')
  expect(await sheet.evaluate((el) => el.contains(document.activeElement))).toBe(true)
  await page.keyboard.press('Escape')
  await expect(sheet).toBeHidden()

  if ((viewport?.width ?? 0) < 1024) {
    await page.getByRole('button', { name: 'Menu' }).click()
    await page.getByRole('dialog').getByRole('link', { name: 'Reports' }).click()
    await expect(page.getByRole('heading', { level: 1, name: 'Reports' })).toBeFocused()
  }
})
