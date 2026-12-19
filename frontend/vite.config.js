import { defineConfig } from 'vite'
import http from 'node:http'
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
    plugins: [react(), {
      name: 'empathia-public-origin',
      configureServer(server) {
        // A tunnel still targeting the development port must never serve Vite or its API proxy.
        server.middlewares.use((req, res, next) => {
          const host = (req.headers.host || '').toLowerCase().split(':')[0]
          if (host !== 'empathia.top' && !req.headers['cf-ray']) return next()
          const unavailable = () => {
            if (res.headersSent) return res.destroy()
            res.writeHead(503, {'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store'})
            res.end('Empathia 正式服务暂未启动，请稍后再试。')
          }
          if (host !== 'empathia.top' || !req.url.startsWith('/')) return unavailable()
          const upstream = http.request({
            hostname:'127.0.0.1', port:8080, path:req.url,
            method:req.method, headers:{...req.headers,host:'empathia.top',connection:'close'}
          }, response => {
            res.writeHead(response.statusCode, response.headers)
            response.on('error', () => res.destroy())
            response.pipe(res)
          })
          upstream.on('error', unavailable)
          req.on('aborted', () => upstream.destroy())
          req.pipe(upstream)
        })
      }
    }],
    server: {
      port: 5173,
      allowedHosts: ['empathia.top'],
      proxy: { '/api': { target, changeOrigin: true } },
    },
  }
})
