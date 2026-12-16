import { describe, expect, it, vi } from 'vitest'

describe('config', () => {
  it('own CV is off unless VITE_OWN_CV is "on"', async () => {
    vi.stubEnv('VITE_OWN_CV', 'true')
    vi.resetModules()
    expect((await import('./config')).config.ownCv).toBe(false)
    vi.stubEnv('VITE_OWN_CV', 'on')
    vi.resetModules()
    expect((await import('./config')).config.ownCv).toBe(true)
    vi.unstubAllEnvs()
  })

  it('links point to the repo and LinkedIn', async () => {
    const { config } = await import('./config')
    expect(config.links).toEqual({
      github: 'https://github.com/GhassanAbuKhaled/cv-job-matcher',
      linkedin: 'https://www.linkedin.com/in/ghassanabukhaled',
    })
  })
})
