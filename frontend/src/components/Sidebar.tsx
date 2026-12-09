import { NavLink, useParams } from 'react-router-dom'
import { STAGES } from '../lib/constants'

/** 左侧导航：全局入口 + （在运行内时）四阶段进度。基准是青枫那套「图标导航 + 金色选中」。 */
export default function Sidebar({ active, stage }: { active?: string; stage?: string }) {
  const { runNo } = useParams()

  // 进度 ✓ 看的是「运行跑到哪」（stage）；导航高亮看的是「当前页面是谁」（active）。
  // 创作工坊页只传 stage：进度照走，但阶段项不和「创作工坊」一起亮。
  const stageIndex = STAGES.findIndex((s) => s.key === (stage ?? active))

  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="mark">漫</span>
        <span className="name">
          漫剧 <span>STUDIO</span>
        </span>
      </div>

      <div className="navgroup">
        <div className="cap">创作</div>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/projects" end>
          <span className="ico">▤</span>我的项目
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/projects/new">
          <span className="ico">＋</span>新建创作
        </NavLink>
        {/* 创作工坊必须有当前运行才有意义。没运行时以前 to 退化成 /projects，
            和「我的项目」撞成同一个路径，两个 NavLink 同时点亮。
            现在没运行就渲染成禁用态：不亮、不可点、给一句为什么。 */}
        {runNo ? (
          <NavLink
            className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`}
            to={`/runs/${runNo}/workbench`}
          >
            <span className="ico">✎</span>创作工坊
          </NavLink>
        ) : (
          <span className="navitem off" title="先从「我的项目」里打开一个项目">
            <span className="ico">✎</span>创作工坊
          </span>
        )}
      </div>

      {runNo ? (
        <div className="navgroup">
          <div className="cap">本运行 · 四阶段</div>
          {STAGES.map((s, i) => {
            const on = s.key === active
            const done = stageIndex > i
            // 只有「当前运行所处的阶段」才可点：一次运行只跑一个阶段，
            // 点别的阶段会跳到当前 runNo 下不存在的页面（空白页），比不可点更让人困惑。
            const current = s.key === (stage ?? active)
            if (!current) {
              return (
                <span
                  key={s.key}
                  className="navitem off"
                  title={
                    done
                      ? '这个阶段已经完成，产物可在创作工坊里看'
                      : '还没开始：跑完当前阶段后，在创作工坊点「进入下一阶段」'
                  }
                >
                  <span className="ico">{done ? '✓' : i + 1}</span>
                  {s.label}
                  <span className="tail">{s.gates} 门</span>
                </span>
              )
            }
            return (
              <NavLink
                key={s.key}
                className={`navitem ${on ? 'on' : ''}`}
                to={`/runs/${runNo}/${s.route}`}
                style={{ color: on ? 'var(--accent)' : undefined }}
              >
                <span className="ico">{i + 1}</span>
                {s.label}
                <span className="tail">{s.gates} 门</span>
              </NavLink>
            )
          })}
        </div>
      ) : null}

      <div className="navgroup">
        <div className="cap">维护</div>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/workflow">
          <span className="ico">⌗</span>流程模板
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/skills">
          <span className="ico">▦</span>行业知识
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/rules">
          <span className="ico">◎</span>规则与判据
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/evals">
          <span className="ico">◇</span>评测与对比
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/reconcile">
          <span className="ico">⇄</span>对账中心
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/audit">
          <span className="ico">☰</span>运行审计
        </NavLink>
        <NavLink className={({ isActive }) => `navitem ${isActive ? 'on' : ''}`} to="/admin/budget">
          <span className="ico">◫</span>预算与额度
        </NavLink>
      </div>
    </aside>
  )
}
