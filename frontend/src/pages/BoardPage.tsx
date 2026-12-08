import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type BoardShot, type BoardView } from '../api/client'
import PageShell from '../components/PageShell'
import { DEMO_SHOTS } from '../lib/demo'

/**
 * 分镜表：机位/运镜/转场全部来自 board.storyboard 真产物。
 *
 * 没跑到分镜环节（live=false）时降级到演示数据并明示「占位数据」——
 * 页面结构保持可看，但绝不把占位数据假装成这次运行的结果。
 */
export default function BoardPage() {
  const { runNo = '' } = useParams()
  const [data, setData] = useState<BoardView | null>(null)
  const [sel, setSel] = useState<number | null>(null)

  const load = useCallback(async () => {
    if (!runNo) return
    try {
      const d = await api.board(runNo)
      setData(d)
      setSel(d.shots?.[0]?.no ?? null)
    } catch {
      setData(null)
    }
  }, [runNo])

  useEffect(() => {
    void load()
  }, [load])

  const live = !!data?.live
  // 占位数据归一成 BoardShot 形状：两个来源一套渲染，不做双分支模板
  const shots: BoardShot[] = live
    ? (data?.shots ?? [])
    : DEMO_SHOTS.map((s) => ({
        no: s.no,
        size: s.size,
        durationSec: s.sec,
        action: s.action,
        cameraMove: '固定',
        cameraReason: '',
        transition: '',
        anchor: '',
        aiFlag: false,
      }))
  const shot = shots.find((s) => s.no === sel) ?? shots[0]

  return (
    <PageShell
      eyebrow="BOARD · 分镜表"
      title="分镜表"
      sub="一镜一行；机位、运镜动机、转场都是分镜规格引擎规整过的真数据"
      active="BOARD"
      right={
        live ? (
          <>
            <span className="chip ok">已读产物</span>
            <span className="chip mute">
              第 {data?.episodeNo} 集 · {data?.shotCount} 镜 · {data?.totalDurationSec} 秒
            </span>
          </>
        ) : (
          <span className="chip mute">{runNo ? '还没跑到分镜环节 · 占位数据' : '占位数据'}</span>
        )
      }
      inspector={
        shot ? (
          <div className="panel" style={{ display: 'grid', gap: 'var(--s-4)' }}>
            <div>
              <div className="t-11">选中</div>
              <div className="t-16">SHOT {String(shot.no).padStart(3, '0')} · {shot.size}</div>
            </div>
            <div className="inset">
              <div className="t-11">时长</div>
              <div className="t-13">{shot.durationSec}s（区间 3–15）</div>
            </div>
            <div className="inset">
              <div className="t-11">机位</div>
              <div className="t-13">{shot.cameraMove || '固定'}</div>
              {shot.cameraReason ? (
                <div className="t-11" style={{ color: 'var(--text-2)', marginTop: 4 }}>
                  运镜动机：{shot.cameraReason}
                </div>
              ) : null}
            </div>
            <div className="inset">
              <div className="t-11">转场</div>
              <div className="t-13">{shot.transition || '切'}</div>
            </div>
            <div className="inset">
              <div className="t-11">场景锚点</div>
              <div className="t-12">{shot.anchor || '—'}</div>
            </div>
            {'aiFlag' in shot && shot.aiFlag ? (
              <div className="inset" style={{ color: 'var(--warning)' }}>
                AI 生成画面 · 外发须带标识
              </div>
            ) : null}
          </div>
        ) : (
          <div className="panel">
            <div className="t-12">先在工作台派发分镜环节。</div>
          </div>
        )
      }
    >
      {live && data?.characters?.length ? (
        <div className="card" style={{ marginBottom: 'var(--s-4)', display: 'flex', gap: 'var(--s-2)', flexWrap: 'wrap' }}>
          <span className="t-12" style={{ color: 'var(--text-3)' }}>本集角色：</span>
          {data.characters.map((c) => (
            <span key={c.anchor} className="chip mute">{c.name} ({c.anchor})</span>
          ))}
        </div>
      ) : null}

      <div className="shots">
        <div className="row head">
          <span>镜</span><span>景别</span><span>时长</span><span>动作</span><span>机位</span><span>转场</span>
        </div>
        {shots.map((s) => (
          <div
            key={s.no}
            className={`row ${s.no === sel ? 'active' : ''}`}
            onClick={() => setSel(s.no)}
            style={{ cursor: 'pointer' }}
          >
            <span className="t-11">{String(s.no).padStart(3, '0')}</span>
            <span className="t-11">{s.size}</span>
            <span>{s.durationSec}s</span>
            <span className="t-13">{s.action}</span>
            <span className="t-11">{s.cameraMove || '固定'}</span>
            <span className="t-11">{s.transition || '切'}</span>
          </div>
        ))}
      </div>
    </PageShell>
  )
}
