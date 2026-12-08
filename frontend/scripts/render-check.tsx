/**
 * 渲染冒烟检查：把 13 个页面在 Node 里服务端渲染一遍，确认能真渲染出内容。
 * 用途：交付前自查，替代「打开浏览器看一眼」。不参与生产构建。
 *
 * 跑法：
 *   npx esbuild scripts/render-check.tsx --bundle --platform=node --format=cjs \
 *     --outfile=.tmp/render.cjs --loader:.css=empty && node .tmp/render.cjs
 */
import { renderToString } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import App from '../src/App'

const ROUTES = [
  '/projects',
  '/projects/new',
  '/runs/R-DEMO-1/workbench',
  '/runs/R-DEMO-1/market',
  '/runs/R-DEMO-1/story',
  '/runs/R-DEMO-1/board',
  '/runs/R-DEMO-1/assets',
  '/runs/R-DEMO-1/media',
  '/runs/R-DEMO-1/final',
  '/runs/R-DEMO-1/timeline',
  '/admin/budget',
  '/admin/rules',
  '/admin/evals',
  '/admin/workflow',
  '/admin/skills',
  '/admin/reconcile',
  '/admin/audit',
]

let failed = 0
for (const route of ROUTES) {
  try {
    const html = renderToString(
      <MemoryRouter initialEntries={[route]}>
        <App />
      </MemoryRouter>,
    )
    // 判据：有像样的 HTML 结构，且去掉标签后有可见文本（空壳或白屏会远低于这个量）
    const text = html.replace(/<[^>]+>/g, '').trim()
    const ok = html.length > 800 && text.length > 60
    if (!ok) failed++
    console.log(`${ok ? 'OK  ' : 'FAIL'} ${route.padEnd(34)} html=${String(html.length).padStart(6)} 文本=${text.length}`)
    if (!ok) console.log('     ' + text.slice(0, 120))
  } catch (e) {
    failed++
    console.log(`FAIL ${route} 渲染异常：${(e as Error).message}`)
  }
}

console.log(failed === 0 ? `\n${ROUTES.length} 条路由全部渲染成功` : `\n${failed} 条路由渲染失败`)
process.exit(failed === 0 ? 0 : 1)
