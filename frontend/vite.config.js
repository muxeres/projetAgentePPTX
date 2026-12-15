import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')

  const apiKey =
    process.env.TEMPLATE_PILOT_API_KEY ||
    env.TEMPLATE_PILOT_API_KEY ||
    ''

  return {
    plugins: [vue()],

    server: {
      host: '127.0.0.1',
      port: 5173,
      strictPort: true,

      proxy: {
        '/api': {
          target: 'http://127.0.0.1:8000',
          changeOrigin: true,

          rewrite: path =>
            path.replace(/^\/api(?=\/|$)/, ''),

          configure: proxy => {
            proxy.on('proxyReq', proxyReq => {
              proxyReq.removeHeader('Authorization')

              if (apiKey.length >= 32) {
                proxyReq.setHeader(
                  'Authorization',
                  `Bearer ${apiKey}`
                )
              }
            })
          }
        }
      }
    }
  }
})