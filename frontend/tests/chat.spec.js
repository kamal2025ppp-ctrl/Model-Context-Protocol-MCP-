import { submitLogin } from './submitLogin.js'
import { test, expect } from '@playwright/test'
import { interpret, planFor } from '../public/chat/gateway.js'

test.use({trace: 'off'})

test('fail closed on incomplete results, unapproved content and ambiguous tools', () => {
  const result = { content: [{type:'text', text:'private'}], isError:false,
    _meta:{sentinelCallId:42, sentinelDecision:'ALLOW', sentinelExecutionStatus:'SUCCEEDED'} }
  expect(interpret(result).output).toBeUndefined()
  const hold = {_meta:{sentinelDecision:'DENY',sentinelContained:true,sentinelCallId:42}}
  expect(interpret(hold)).toEqual({id:42,state:'contained'})
  result._meta.sentinelResponseStatus = 'BLOCKED'
  expect(interpret(result)).toEqual({id:42,state:'blocked'})
  expect(planFor('Read F001', ['s1.read_record','s2.read_record'])).toBeNull()
  expect(planFor('Read F001 and update F002', ['s1.read_record'])).toBeNull()
})

async function login(page, user) {
  await page.goto('/ui/')
  await page.getByTestId('username').fill(user)
  await page.getByTestId('password').fill('browser-test-only-2026')
  await submitLogin(page, page.locator('.login-card button[type=submit]').first())
  await expect(page.getByTestId('signed-in-username')).toHaveText(user)
}

async function contextHeaders(page){return {'X-Sentinel-Context':await page.evaluate(()=>sessionStorage.getItem('sentinel-browser-context'))}}

async function post(page, path, data) {
  const context = await contextHeaders(page)
  const cookie = (await page.context().cookies()).find(c => c.name === 'sentinel_csrf_' + context['X-Sentinel-Context'])
  const response = await page.request.post('/api/v1' + path, {
    headers: { ...context, Origin: new URL(page.url()).origin, 'X-CSRF-Token': cookie.value }, data
  })
  expect(response.status()).toBe(200)
  return response.json()
}

test('local chat through MCP, policy denial and separate human review', async ({page, browser}) => {
  await login(page, 'demo-admin')
  const agents = await (await page.request.get('/api/v1/agents',{headers:await contextHeaders(page)})).json()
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
  const reviewer = await page.context().newPage()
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

test('dashboard chat delegates only owned agents and preserves the session on minimize', async ({page}) => {
  await login(page, 'demo-admin')
  const requests = []
  let calls = 0
  page.on('request', request => {
    if (request.url().includes('/chat/') && request.url().endsWith('/mcp')) {
      requests.push(request.headers().authorization !== undefined)
      if (request.method() === 'POST' && request.postDataJSON()?.method === 'tools/call') calls++
    }
  })
  const frame = page.frameLocator('iframe[src*="dashboard=1"]')
  await page.getByTestId('chat-menu').click()
  await expect(frame.locator('#key')).toBeHidden()
  await expect(frame.locator('#agent')).toBeEnabled()
  await expect(frame.locator('#agent option')).toHaveCount(3)
  await frame.locator('#agent').selectOption({label:'Inventory Agent'})
  const id = await frame.locator('#agent').inputValue()
  await frame.locator('#connect button').click()
  await expect(frame.locator('#tools')).toContainText('read_record')
  const reviewer = await page.context().newPage()
  await login(reviewer,'demo-approver')
  await expect(page.getByTestId('signed-in-username')).toHaveText('demo-admin')
  await expect(frame.locator('#tools')).toContainText('read_record')
  await frame.locator('#suggestions button').first().click()
  await frame.locator('#composer button').click()
  await expect(frame.locator('article')).toHaveAttribute('data-state','allowed')
  await page.getByTestId('minimize-chat').click()
  await expect(page.locator('.chat-panel')).toBeHidden()
  await page.setViewportSize({width:390,height:820})
  await page.getByTestId('chat-bubble').click()
  await expect(frame.locator('pre')).toBeVisible()
  await frame.locator('#suggestions button').nth(1).click()
  await frame.locator('#composer button').click()
  await expect(frame.locator('article').last()).toHaveAttribute('data-state','denied')
  await frame.locator('#suggestions button').nth(2).click()
  await frame.locator('#composer button').click()
  const update = frame.locator('article').last()
  await expect(update).toHaveAttribute('data-state','waiting')
  const approval = await update.locator('.approval').innerText()
  await expect(update.locator('button')).toHaveCount(0)
  const beforeReview = calls
  await reviewer.bringToFront()
  await reviewer.goto('/ui/#/review-notifications')
  await expect(reviewer.locator('.reviewer-queue')).toBeVisible()
  await expect(reviewer.locator('.reviewer-queue tbody')).toContainText(/update_record|Update record/i)
  await post(reviewer,'/approvals/' + approval + '/approve',{note:'Reviewed in a separate tab'})
  await page.bringToFront()
  await expect(update).toHaveAttribute('data-state','approved',{timeout:15000})
  expect(calls).toBe(beforeReview)
  await update.locator('button').click()
  await expect(frame.locator('article').last()).toHaveAttribute('data-state','allowed')
  await expect(update.locator('button')).toHaveCount(0)
  expect(calls).toBe(beforeReview + 1)
  await frame.locator('#suggestions button').nth(2).click()
  await frame.locator('#composer button').click()
  const rejected = frame.locator('article').last()
  await expect(rejected).toHaveAttribute('data-state','waiting')
  const rejection = await rejected.locator('.approval').innerText()
  await post(reviewer,'/approvals/' + rejection + '/reject',{note:'Rejected in separate tab'})
  await expect(rejected).toHaveAttribute('data-state','rejected',{timeout:15000})
  await expect(rejected.locator('button')).toHaveCount(0)
  expect(calls).toBe(beforeReview + 2)
  expect(requests.length).toBeGreaterThanOrEqual(5)
  expect(requests.every(hasBearer => !hasBearer)).toBeTruthy()
  const endpoint = '/api/v1/chat/' + id + '/mcp'
  const origin = new URL(page.url()).origin
  const data = {jsonrpc:'2.0',id:1,method:'tools/list',params:{}}
  const missingCsrf = await page.request.post(endpoint,{headers:{...await contextHeaders(page),Origin:origin},data})
  expect(missingCsrf.status()).toBe(403)
  await reviewer.close()
})

test('approvers cannot open or invoke dashboard chat', async ({page}) => {
  await login(page,'demo-approver')
  await expect(page.locator('.response-launch')).toHaveCount(0)
  const restricted = await page.request.get('/api/v1/threat-response',{headers:await contextHeaders(page)})
  expect(restricted.status()).toBe(403)
  await expect(page.getByTestId('chat-menu')).toHaveCount(0)
  await expect(page.getByTestId('chat-bubble')).toHaveCount(0)
  expect((await page.request.get('/api/v1/chat/agents',{headers:await contextHeaders(page)})).status()).toBe(403)
  const context = await contextHeaders(page)
  const cookie = (await page.context().cookies()).find(c => c.name === 'sentinel_csrf_' + context['X-Sentinel-Context'])
  const response = await page.request.post('/api/v1/chat/1/mcp',{
    headers:{...context,Origin:new URL(page.url()).origin,'X-CSRF-Token':cookie.value},
    data:{jsonrpc:'2.0',id:1,method:'tools/list'}
  })
  expect(response.status()).toBe(403)
})

test('Qwen mode previews an untrusted proposal before the live gateway decides', async ({page}) => {
  await login(page, 'demo-admin')
  const frame = page.frameLocator('iframe[src*="dashboard=1"]')
  await page.getByTestId('chat-bubble').click()
  await expect(frame.locator('#agent')).toBeEnabled()
  await frame.locator('#agent').selectOption({label:'Inventory Agent'})
  await frame.locator('#model').selectOption('ollama')
  await frame.locator('#connect button').click()
  await expect(frame.locator('#tools')).toContainText('read_record')
  const tool = (await frame.locator('#tools code').allTextContents()).find(x => x.endsWith('.read_record'))
  // The real server must reject this even when the model is disabled in CI.
  const secret = 'password: synthetic-browser-test-value'
  await frame.locator('#prompt').fill(secret)
  await frame.locator('#composer button').click()
  await expect(frame.locator('article').last()).toHaveAttribute('data-state','dlpBlocked')
  await expect(frame.locator('#messages')).not.toContainText(secret)
  await expect(frame.locator('#history')).not.toContainText(secret)
  await expect(frame.locator('#prompt')).toHaveValue('')
  for (const state of ['dlpBlocked', 'modelCooldown']) {
    const count = await frame.locator('article').count()
    await frame.locator('#prompt').fill(secret)
    await frame.locator('#composer button').click()
    await expect(frame.locator('article')).toHaveCount(count + 1)
    await expect(frame.locator('article').last()).toHaveAttribute('data-state',state)
  }
  await expect(frame.locator('#messages')).not.toContainText(secret)
  await expect(frame.locator('#history')).not.toContainText(secret)
  let requested = 0
  await page.route('**/api/v1/chat/*/plan', async route => {
    expect(route.request().postDataJSON()).toEqual({prompt:'Read record F003'})
    await route.fulfill({json:{text:'',plan:{name:tool,args:{record_id:'F003'}}}})
  })
  page.on('request', request => {
    if (request.url().endsWith('/mcp') && request.method() === 'POST' &&
        request.postDataJSON()?.method === 'tools/call') requested++
  })
  await frame.locator('#prompt').fill('Read record F003')
  await frame.locator('#composer button').click()
  await expect(frame.locator('article').last()).toHaveAttribute('data-state','proposed')
  await expect(frame.locator('article pre')).toContainText('F003')
  const card = frame.locator('article').last()
  await expect(card.locator('.proposal')).toBeVisible()
  await expect(card.locator('.proposal bdi').last()).toHaveText('F003')
  await expect(card.locator('.proposal bdi').nth(1)).toHaveText(tool)
  expect(requested).toBe(0)
  await card.locator('.cancel-proposal').click()
  await expect(card).toHaveAttribute('data-state','cancelled')
  expect(requested).toBe(0)
  await page.setViewportSize({width:390,height:820})
  await frame.locator('#prompt').fill('Read record F003')
  await frame.locator('#composer button').click()
  await expect(card).toHaveAttribute('data-state','proposed')
  expect(await frame.locator('html').evaluate(e => e.scrollWidth <= e.clientWidth)).toBeTruthy()
  await card.locator('.choice button.primary').click()
  await expect(frame.locator('article').last()).toHaveAttribute('data-state','denied')
  expect(requested).toBe(1)
  await expect(frame.locator('article pre')).toHaveCount(0)
})

test('response controls follow the signed-in role and validate settings', async ({page}) => {
  await login(page, 'demo-security')
  await page.locator('.response-launch').click()
  const dialog = page.locator('dialog[aria-labelledby="response-title"]')
  await expect(dialog.getByTestId('response-mode')).toBeVisible()
  const threshold = dialog.locator('input[name=threshold]')
  await expect(threshold).toBeEnabled()
  await threshold.fill('1')
  expect(await threshold.evaluate(el => el.validity.rangeUnderflow)).toBe(true)
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
})

test('response configuration is read-only for the auditor', async ({page}) => {
  await login(page, 'demo-auditor')
  await page.locator('.response-launch').click()
  await expect(page.locator('dialog[open] input[name=threshold]')).toBeDisabled()
  await expect(page.locator('dialog[open] button[type=submit]')).toHaveCount(0)
})
