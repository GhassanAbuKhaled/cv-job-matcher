/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { IMPRESSUM, ownCvBuildError } from './src/content/impressum.ts'

// base './' so the build works under any GitHub Pages path (e.g. /cv-job-matcher/).
export default defineConfig(({ command, mode }) => {
  // Own CVs show the full privacy notice, which needs the controller's address: a build with
  // VITE_OWN_CV=on stops until web/src/content/impressum.ts is filled in (doc 16).
  if (command === 'build') {
    const error = ownCvBuildError(loadEnv(mode, process.cwd(), 'VITE_').VITE_OWN_CV === 'on', IMPRESSUM)
    if (error) throw new Error(error)
  }
  return {
    base: './',
    plugins: [react(), tailwindcss()],
    test: {
      environment: 'jsdom',
      setupFiles: './src/test/setup.ts',
      css: false,
    },
  }
})
