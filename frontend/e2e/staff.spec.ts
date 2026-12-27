import { fileURLToPath } from 'node:url'
import { expect, type Page, test } from '@playwright/test'
import { expectNoAxeViolations, kpi, signIn } from './helpers'

const sample = (name: string) =>
  fileURLToPath(new URL(`../../backend/app/samples/${name}`, import.meta.url))

async function funnelCount(page: Page, stage: string) {
  const cell = page.getByRole('region', { name: 'Application funnel' }).getByRole('row', { name: new RegExp(`^${stage}`) }).getByRole('cell')
  const texts = await cell.allInnerTexts()
  return Number(texts.find((t) => /^[\d,]+$/.test(t.trim()))?.replace(',', ''))
}

test('coordinator imports valid rows, and a second import adds nothing', async ({ page }) => {
  await signIn(page, 'coordinator')
  const pending = await kpi(page, 'Pending verification')
  await page.goto('/reports')
  await expect(page.getByRole('rowheader', { name: 'Submitted' })).toBeVisible()
  const submitted = await funnelCount(page, 'Submitted')

  await page.goto('/imports')
  await page.getByLabel('Choose a CSV file').setInputFiles(sample('messy_applications.csv'))
  await expect(page.getByText('Nothing has been saved.')).toBeVisible()
  await page.getByRole('button', { name: 'Import valid rows (12)' }).click()
  await expect(page.getByText('Saved 12 applications')).toBeVisible()
  await expect(page.getByText('Skipped 14: 2 duplicate, 12 invalid.')).toBeVisible()
  await expectNoAxeViolations(page)

  await page.getByLabel('Choose a CSV file').setInputFiles(sample('messy_applications.csv'))
  const button = page.getByRole('button', { name: 'Import valid rows (0)' })
  await expect(button).toBeDisabled()
  await expect(page.getByText('There are no new valid rows to save.')).toBeVisible()

  await page.goto('/')
  await expect.poll(() => kpi(page, 'Pending verification')).toBe(pending + 12)
  await page.goto('/reports')
  await expect.poll(() => funnelCount(page, 'Submitted')).toBe(submitted + 12)
})

test('overlapping files import only their new rows', async ({ page }) => {
  await signIn(page, 'coordinator')
  await page.goto('/imports')
  await page.getByLabel('Choose a CSV file').setInputFiles(sample('clean_applications.csv'))
  await page.getByRole('button', { name: 'Import valid rows (40)' }).click()
  await expect(page.getByText('Saved 40 applications')).toBeVisible()
  await page.getByLabel('Choose a CSV file').setInputFiles(sample('overlap_applications.csv'))
  await page.getByRole('button', { name: 'Import valid rows (20)' }).click()
  await expect(page.getByText('Skipped 20: 20 duplicate, 0 invalid.')).toBeVisible()
})

test('reviewer returns an overdue item and the history shows why', async ({ page }) => {
  await signIn(page, 'reviewer')
  await page.goto('/verification?view=overdue')
  await page.getByRole('button', { name: 'Review the first record' }).click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByText('Overdue review')).toBeVisible()
  await sheet.getByRole('button', { name: 'Return for correction' }).click()
  await sheet.getByRole('button', { name: 'Return for correction' }).click()
  await expect(sheet.getByText('Enter a reason first.')).toBeVisible()
  await sheet.getByLabel('What needs correcting?').fill('Résumé is missing the second page.')
  await sheet.getByRole('button', { name: 'Return for correction' }).click()
  await expect(sheet.getByText('This application is now “Needs correction”.')).toBeVisible()
  const last = sheet.getByRole('listitem').last()
  await expect(last).toContainText('Returned for correction')
  await expect(last).toContainText('Résumé is missing the second page.')
  await sheet.getByRole('button', { name: 'Send back to queue' }).click()
  await sheet.getByLabel('What was corrected?').fill('Second page added.')
  await sheet.getByRole('button', { name: 'Send back to queue' }).click()
  await expect(sheet.getByText('now “Pending verification”')).toBeVisible()
})

test('verifying a record moves the report by exactly one', async ({ page }) => {
  await signIn(page, 'reviewer')
  await page.goto('/reports')
  await expect(page.getByRole('rowheader', { name: 'Verified' })).toBeVisible()
  const before = await funnelCount(page, 'Verified')
  await page.goto('/verification')
  await page.getByRole('button', { name: 'Review the first record' }).click()
  await page.getByRole('button', { name: 'Mark verified' }).click()
  await expect(page.getByText('now “Verified”')).toBeVisible()
  await page.goto('/reports')
  await expect.poll(() => funnelCount(page, 'Verified')).toBe(before + 1)
})

test('a second reviewer is told when the record already changed', async ({ page, browser }) => {
  await signIn(page, 'reviewer')
  await page.goto('/verification')
  await page.getByRole('button', { name: 'Review the first record' }).click()
  await expect(page.getByRole('button', { name: 'Mark verified' })).toBeVisible()

  const other = await browser.newPage()
  await signIn(other, 'reviewer')
  await other.goto(page.url())
  await other.getByRole('button', { name: 'Mark verified' }).click()
  await expect(other.getByText('now “Verified”')).toBeVisible()
  await other.close()

  await page.getByRole('button', { name: 'Mark verified' }).click()
  await expect(page.getByRole('alert')).toContainText('Someone else changed this application')
  await page.getByRole('button', { name: 'Load the latest version' }).click()
  await expect(page.getByRole('dialog').getByText('Your reviewer role has no actions')).toBeVisible()
})

test('coordinator advances a verified application, then signs out', async ({ page }) => {
  await signIn(page, 'coordinator')
  await page.goto('/drives/DRV-026?stage=verified')
  await page.getByRole('button', { name: /^Open APP-/ }).first().click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByRole('button', { name: 'Mark verified' })).toHaveCount(0)
  await sheet.getByRole('button', { name: 'Shortlist' }).click()
  await expect(sheet.getByText('now “Shortlisted”')).toBeVisible()
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByText('You are viewing the public demo')).toBeVisible()
})
