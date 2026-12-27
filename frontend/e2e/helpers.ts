import AxeBuilder from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

export async function signIn(page: Page, role: 'coordinator' | 'reviewer') {
  await page.goto('/sign-in')
  await page.getByLabel('Username').fill(`e2e.${role}`)
  await page.getByLabel('Password').fill('e2e-only-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText(`${role === 'reviewer' ? 'Reviewer' : 'Coordinator'} (local)`)).toBeVisible()
}

export async function expectNoAxeViolations(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' | ')}`)).toEqual([])
}

/** "1 to 20 of 63 applications" becomes 63. */
export async function listTotal(page: Page, noun: string) {
  const text = await page.getByText(new RegExp(`of [\\d,]+ ${noun}$`)).innerText()
  return Number(/of ([\d,]+)/.exec(text)?.[1]?.replace(',', ''))
}

export async function kpi(page: Page, label: string) {
  const text = await page.getByRole('link', { name: new RegExp(`^${label}`) }).innerText()
  return Number(/^\d[\d,]*$/m.exec(text)?.[0].replace(',', ''))
}
