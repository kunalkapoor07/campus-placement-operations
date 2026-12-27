import { expect, test } from '@playwright/test'
import { expectNoAxeViolations, kpi, listTotal } from './helpers'

test('visitor explores the overview and follows a KPI to the matching list', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
  await expect(page.getByText('Synthetic demo', { exact: true })).toBeVisible()
  const overdue = await kpi(page, 'Overdue reviews')
  expect(overdue).toBeGreaterThan(0)
  await page.getByRole('link', { name: /^Overdue reviews/ }).click()
  await expect(page).toHaveURL(/view=overdue/)
  await expect(page.getByLabel('Show')).toHaveValue('overdue')
  expect(await listTotal(page, 'applications')).toBe(overdue)
})

test('the demo guide leads to an overdue review, a drive and the funnel', async ({ page }) => {
  for (const [stop, check] of [
    ['An overdue review', () => expect(page.getByRole('dialog').getByText('Overdue review')).toBeVisible()],
    ['A busy upcoming drive', () => expect(page.getByRole('heading', { name: 'Applications', exact: true })).toBeVisible()],
    ['The application funnel', () => expect(page.getByRole('heading', { name: 'Application funnel' })).toBeInViewport()],
  ] as const) {
    await page.goto('/')
    await page.getByRole('button', { name: 'Explore the demo' }).click()
    await page.getByRole('link', { name: new RegExp(stop) }).click()
    await check()
  }
})

test('visitor filters the queue, opens a record and sees no actions', async ({ page }) => {
  await page.goto('/verification')
  const total = await listTotal(page, 'applications')
  await page.getByLabel('Drive').selectOption('DRV-026')
  await expect.poll(() => listTotal(page, 'applications')).toBeLessThan(total)
  await page.getByRole('button', { name: /^Open APP-/ }).first().click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByRole('heading', { name: 'History' })).toBeVisible()
  await expect(sheet.getByText('This demo is read-only')).toBeVisible()
  await expect(sheet.getByRole('button', { name: 'Mark verified' })).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(sheet).toBeHidden()

  await page.getByLabel('Search').fill('no such student')
  await expect(page.getByText('Nothing matches these filters')).toBeVisible()
  await page.getByRole('button', { name: 'Clear filters' }).click()
  await expect.poll(() => listTotal(page, 'applications')).toBe(total)
})

test('visitor finds a drive and filters its applications by stage', async ({ page }) => {
  await page.goto('/drives')
  await page.getByLabel('Search').fill('Junoverge')
  await page.getByRole('link', { name: 'Risk Analyst' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Risk Analyst' })).toBeFocused()
  const offered = page.getByRole('button', { name: /^Offered/ })
  const count = Number((await offered.innerText()).match(/\d+/)?.[0])
  await offered.click()
  await expect.poll(() => listTotal(page, 'applications')).toBe(count)

  await page.goto('/drives/DRV-031')
  await expect(page.getByText('No applications yet')).toBeVisible()
  await page.goto('/drives/DRV-999')
  await expect(page.getByRole('alert')).toContainText('was not found')
})

test('visitor dry-runs the messy CSV and nothing is saved', async ({ page, request }) => {
  const writes: string[] = []
  page.on('request', (r) => r.method() !== 'GET' && writes.push(`${r.method()} ${r.url()}`))
  await page.goto('/imports')
  await page.getByRole('button', { name: 'Preview the messy sample' }).click()
  await expect(page.getByText('Dry run complete. No records were saved.')).toBeVisible()
  await expect(page.getByText('No drive “DRV-999”')).toBeVisible()
  await expect(page.getByText('student_id is required.').first()).toBeVisible()
  await expect(page.getByRole('button', { name: /^Import valid rows/ })).toHaveCount(0)
  expect(writes).toEqual([])
  expect(await (await request.get('/api/imports')).json()).toEqual([])
  await expectNoAxeViolations(page)
})

test('reports show a safe empty state and defined denominators', async ({ page }) => {
  await page.goto('/reports')
  await expect(page.getByRole('rowheader', { name: 'Submitted' })).toBeVisible()
  await page.getByLabel('Period').selectOption('before')
  await expect(page.getByText('No applications in this period')).toBeVisible()
  await expect(page.getByText('No offers issued in this period')).toBeVisible()
  await expect(page.getByText(/NaN|Infinity/)).toHaveCount(0)
})

test('direct API writes are refused without a session', async ({ request }) => {
  const action = await request.post('/api/applications/1/actions', {
    data: { action: 'verify', expected_version: 1 },
  })
  expect(action.status()).toBe(401)
  const upload = await request.post('/api/imports', {
    multipart: {
      file: { name: 'a.csv', mimeType: 'text/csv', buffer: Buffer.from('x') },
      expected_sha256: '0'.repeat(64),
      idempotency_key: 'anonymous-key',
    },
  })
  expect(upload.status()).toBe(401)
})

test('sign-in explains missing fields and wrong details', async ({ page }) => {
  await page.goto('/sign-in')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Enter your username.')).toBeVisible()
  await expect(page.getByLabel('Username')).toBeFocused()
  await expect(page.getByLabel('Username')).toHaveAttribute('aria-invalid', 'true')
  await page.getByLabel('Username').fill('nobody')
  await page.getByLabel('Password').fill('wrong')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toContainText('do not match')
})
