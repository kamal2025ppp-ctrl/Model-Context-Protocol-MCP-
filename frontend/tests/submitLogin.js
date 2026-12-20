// The live single-worker demo limits logins across all browser contexts.
export async function submitLogin(page, button) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const pending = page.waitForResponse(r =>
      r.request().method() === 'POST' && new URL(r.url()).pathname === '/api/v1/auth/login')
    await button.click()
    const response = await pending
    if (response.status() === 200) return
    const error = await response.json()
    if (response.status() !== 429 || error.error !== 'LOGIN_RATE_LIMITED' || attempt !== 0)
      throw new Error('Login failed: ' + response.status() + ' ' + error.error)
    const seconds = Number(response.headers()['retry-after'])
    if (!Number.isInteger(seconds) || seconds < 1 || seconds > 60) throw new Error('Invalid Retry-After')
    await page.waitForTimeout(seconds * 1000 + 250)
  }
}
