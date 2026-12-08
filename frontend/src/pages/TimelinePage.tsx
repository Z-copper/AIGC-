import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type TimelineEvent } from '../api/client'
import PageShell from '../components/PageShell'
import { DEMO_TIMELINE } from '../lib/demo'

export default function TimelinePage() {
  const { runNo = '' } = useParams()
  const [events, setEvents] = useState<TimelineEvent[]>(DEMO_TIMELINE)
  const [live, setLive] = useState(false)

  const load = useCallback(async () => {
    try {
      const t = await api.timeline(runNo)
      setEvents(t.events)
      setLive(true)
    } catch {
      setLive(false)
    }
  }, [runNo])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <PageShell
      eyebrow="RUN · 时间线"
      title="运行时间线"
      sub="事件只追加不修改，任意时刻都能回放出来"
      right={<span className={live ? 'chip ok' : 'chip mute'}>{live ? '实时' : '占位数据'}</span>}
      inspector={
        <div className="panel" style={{ display: 'grid', gap: 'var(--s-3)' }}>
          <div className="t-16">怎么读</div>
          <div className="t-12">
            一条运行的全部事件按序号追加，不修改。任意时刻的状态都能靠这些事件回放出来，所以崩溃后能接着跑。
          </div>
          <div className="t-11">共 {events.length} 条事件</div>
        </div>
      }
    >
      <div className="shots">
        <div className="row head" style={{ gridTemplateColumns: '48px 180px 130px 140px minmax(0,1fr)' }}>
          <span>序号</span><span>环节</span><span>事件</span><span>任务</span><span>备注</span>
        </div>
        {events.map((e) => (
          <div key={e.seq} className="row" style={{ gridTemplateColumns: '48px 180px 130px 140px minmax(0,1fr)' }}>
            <span className="t-11">#{e.seq}</span>
            <span className="t-12">{e.step}</span>
            <span className="chip mute" style={{ justifySelf: 'start' }}>{e.type}</span>
            <span className="t-11" style={{ fontFamily: 'var(--mono)' }}>{e.taskId}</span>
            <span className="t-11">{e.remark ?? ''}</span>
          </div>
        ))}
      </div>
    </PageShell>
  )
}
