import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backend = 'http://127.0.0.1:5000'
const previewBackend = 'http://127.0.0.1:5001'

async function hasRewards(origin) {
  try {
    const response = await fetch(`${origin}/api/user/rewards/points`, {
      signal: AbortSignal.timeout(1000),
    })
    return response.status === 401
  } catch {
    return false
  }
}

export default defineConfig(async ({ command }) => {
  let target = backend
  if (command === 'serve' && !(await hasRewards(backend)) && await hasRewards(previewBackend)) {
    target = previewBackend
  }
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: { '/api': { target, changeOrigin: true } },
    },
  }
})
