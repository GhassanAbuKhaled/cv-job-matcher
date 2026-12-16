// Build-time settings. Values come from env vars (web/.env.local locally, repository
// secrets / variables in GitHub Actions). No key is stored in git.
const env = import.meta.env

export const config = {
  supabaseUrl: (env.VITE_SUPABASE_URL ?? '').replace(/\/+$/, ''),
  publishableKey: env.VITE_SUPABASE_PUBLISHABLE_KEY ?? '',
  /** Own CVs (upload / paste). Off at launch until the GDPR check. */
  ownCv: env.VITE_OWN_CV === 'on',
  /** Dev-only fake backend for screenshots. */
  mock: env.DEV && env.VITE_MOCK === 'on',
  links: {
    github: 'https://github.com/GhassanAbuKhaled/cv-job-matcher',
    linkedin: 'https://www.linkedin.com/in/ghassanabukhaled',
  },
}
