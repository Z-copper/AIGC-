/**
 * 静态快照：把 13 条路由服务端渲染成独立 HTML（样式内联），
 * 用来在没有浏览器的情况下直接看得见界面。
 * 产物在 docs/preview/，仅作预览，不参与生产构建。
 *
 * 跑法：npm run snapshot
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { renderToString } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import App from '../src/App'

const ROUTES: Array<[string, string]> = [
  ['projects', '/projects'],
  ['projects-new', '/projects/new'],
  ['workbench', '/runs/R-DEMO-1/workbench'],
  ['market', '/runs/R-DEMO-1/market'],
  ['story', '/runs/R-DEMO-1/story'],
  ['board', '/runs/R-DEMO-1/board'],
  ['assets', '/runs/R-DEMO-1/assets'],
  ['media', '/runs/R-DEMO-1/media'],
  ['final', '/runs/R-DEMO-1/final'],
  ['timeline', '/runs/R-DEMO-1/timeline'],
  ['admin-budget', '/admin/budget'],
  ['admin-rules', '/admin/rules'],
  ['admin-evals', '/admin/evals'],
  ['admin-workflow', '/admin/workflow'],
  ['admin-skills', '/admin/skills'],
  ['admin-reconcile', '/admin/reconcile'],
  ['admin-audit', '/admin/audit'],
]

const css = readFileSync('src/styles/theme.css', 'utf-8')
const outDir = resolve('..', 'docs', 'preview')
mkdirSync(outDir, { recursive: true })

for (const [name, route] of ROUTES) {
  const body = renderToString(
    <MemoryRouter initialEntries={[route]}>
      <App />
    </MemoryRouter>,
  )
  const html = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>${name} · 漫剧 STUDIO</title>
<style>
${css}
</style>
</head>
<body>
<div id="root">${body}</div>
<div style="position:fixed;right:12px;bottom:12px;font-size:11px;color:var(--text-3);background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:4px 10px">
  静态快照 · 路由 ${route} · 仅供看版式，交互需起 dev 服务
</div>
</body>
</html>
`
  const file = resolve(outDir, `${name}.html`)
  writeFileSync(file, html, 'utf-8')
  console.log(`写出 ${file.replace(dirname(outDir), 'docs/preview')}  ${html.length} 字节`)
}
console.log(`\n共 ${ROUTES.length} 页，目录：docs/preview/`)
