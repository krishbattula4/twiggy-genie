const base = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '')

export async function checkHealth(signal: AbortSignal): Promise<void> {
  if (!/^\/[a-z0-9/_-]+$/i.test(base) || base.startsWith('//')) {
    throw new Error('Expected a same-origin API path')
  }
  const response = await fetch(base + '/health', { signal, cache: 'no-store' })
  if (!response.ok || (await response.json())?.status !== 'ok') {
    throw new Error('Unexpected health response')
  }
}
