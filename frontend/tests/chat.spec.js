import { test, expect } from '@playwright/test'
import { interpret, planFor } from '../public/chat/gateway.js'

test.use({trace: 'off'})

test('fail closed on incomplete results, unapproved content and ambiguous tools', () => {
  const result = { content: [{type:'text', text:'private'}], isError:false,
    _meta:{sentinelCallId:42, sentinelDecision:'ALLOW', sentinelExecutionStatus:'SUCCEEDED'} }
  expect(interpret(result).output).toBeUndefined()
  result._meta.sentinelResponseStatus = 'BLOCKED'
  expect(interpret(result)).toEqual({id:42,state:'blocked'})
  expect(planFor('Read F001', ['s1.read_record','s2.read_record'])).toBeNull()
  expect(planFor('Read F001 and update F002', ['s1.read_record'])).toBeNull()
})

async function login(page, user) {
  await page.goto('/ui/')
  await page.getByTestId('username').fill(user)
  await page.getByTestId('password').fill('browser-test-only-2026')
  await page.locator('.login-card button[type=submit]').first().click()
  await expect(page.getByTestId('signed-in-username')).toHaveText(user)
}

async function post(page, path, data) {
  const cookie = (await page.context().cookies()).find(c => c.name === 'sentinel_csrf')
  const response = await page.request.post('/api/v1' + path, {
    headers: { Origin: new URL(page.url()).origin, 'X-CSRF-Token': cookie.value }, data
  })
  expect(response.status()).toBe(200)
  return response.json()
}

test('local chat through MCP, policy denial and separate human review', async ({page, browser}) => {
  await login(page, 'demo-admin')
  const agents = await (await page.request.get('/api/v1/agents')).json()
  const agent = agents.items.find(a => a.name === 'Inventory Agent')
  const {credential} = await post(page, '/agents/' + agent.id + '/credentials', {})
  const chat = await browser.newPage()
  await chat.goto(new URL('/ui/chat/', page.url()).href)
  await chat.locator('#key').fill(credential)
  await chat.locator('#connect button').click()
  await expect(chat.locator('#tools')).toContainText('read_record')
  const send = async (example, state) => {
    await chat.locator('#suggestions button').nth(example).click()
    await chat.locator('#composer button').click()
    await expect(chat.locator('article').last()).toHaveAttribute('data-state',state)
  }
  await send(0,'allowed')
  await expect(chat.locator('pre')).toBeVisible()
  await send(1,'denied')
  await expect(chat.locator('article').last().locator('pre')).toHaveCount(0)
  await chat.locator('#language').click()
  await expect(chat.locator('html')).toHaveAttribute('dir','ltr')
  await send(2,'waiting')
  const id = await chat.locator('.approval').innerText()
  await chat.locator('#create').click()
  await expect(chat.locator('article')).toHaveCount(0)
  await chat.locator('nav button').last().click()
  const reviewer = await browser.newPage({baseURL:new URL(page.url()).origin})
  await login(reviewer,'demo-approver')
  await post(reviewer,'/approvals/' + id + '/approve',{note:'Verified demo update in isolated browser test'})
  await chat.locator('article button').click()
  await expect(chat.locator('article').last()).toHaveAttribute('data-state','allowed')
  await expect(chat.locator('article button')).toHaveCount(0)
  await send(2,'waiting')
  const secondId = await chat.locator('.approval').last().innerText()
  expect(secondId).not.toBe(id)
  await chat.locator('article button').click()
  await expect(chat.locator('article').last()).toHaveAttribute('data-state','pending')
  await post(reviewer,'/approvals/' + secondId + '/reject',{note:'Declined duplicate demo request'})
  await chat.locator('article button').click()
  await expect(chat.locator('article').last()).toHaveAttribute('data-state','rejected')
  await expect(chat.locator('article button')).toHaveCount(0)
  await expect(chat.locator('article').last().locator('pre')).toHaveCount(0)
  await chat.setViewportSize({width:390,height:820})
  expect(await chat.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await chat.locator('#exit').click()
  await expect(chat.locator('#key')).toBeVisible()
  await expect(chat.locator('article')).toHaveCount(0)
  await reviewer.close()
  await chat.close()
})
