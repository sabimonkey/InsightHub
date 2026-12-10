import { Alert, Button, Descriptions, Modal, Select, Space, Table, Typography, message } from 'antd'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { checkAnalysisRun, retryAnalysisRun, fetchAnalysisQueue, type AnalysisQueueJob, type AnalysisQueueSummary } from '../../api'

const { Text } = Typography

type Props = {
  open: boolean
  onClose: () => void
}

export function AnalysisQueueModal({ open, onClose }: Props) {
  const [summary, setSummary] = useState<AnalysisQueueSummary | null>(null)
  const [jobs, setJobs] = useState<AnalysisQueueJob[]>([])
  const [loading, setLoading] = useState(false)
  const [detail, setDetail] = useState<AnalysisQueueJob | null>(null)
  const [retrying, setRetrying] = useState(false)
  const [checking, setChecking] = useState(false)
  const [checkNotice, setCheckNotice] = useState<string | null>(null)
  const [confirmRetry, setConfirmRetry] = useState(false)
  const [retryCheckedRun, setRetryCheckedRun] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<string | 'ALL'>('ALL')
  const [errorFilter, setErrorFilter] = useState<'ALL' | '503'>('ALL')

  const filteredJobs = useMemo(() => {
    return jobs.filter((row) => {
      if (statusFilter !== 'ALL' && row.status !== statusFilter) return false
      if (errorFilter === '503') {
        const hay = `${row.error_code ?? ''} ${row.error_message ?? ''}`
        if (!hay.includes('503') && !hay.includes('OVERLOADED')) return false
      }
      return true
    })
  }, [jobs, statusFilter, errorFilter])

  const reload = useCallback(() => {
    setLoading(true)
    void fetchAnalysisQueue()
      .then((body) => {
        if (body.ok) {
          setSummary(body.summary ?? null)
          setJobs(body.jobs ?? [])
        }
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (open) reload()
    else { setDetail(null); setConfirmRetry(false); setCheckNotice(null) }
  }, [open, reload])

  async function inspectTask() {
    if (!detail || checking) return
    const runId = detail.run_id
    setChecking(true)
    try {
      const body = await checkAnalysisRun(runId)
      if (!body.ok) { message.error(body.message || '无法检查任务状态'); return }
      if (body.job) {
        setDetail(current => current?.run_id === runId ? { ...current, ...body.job } : current)
        setJobs(current => current.map(row => row.run_id === runId ? { ...row, ...body.job } : row))
      }
      setRetryCheckedRun(body.job?.can_retry ? runId : null)
      setCheckNotice(['UNKNOWN', 'UNAVAILABLE'].includes(body.queue_status || '')
        ? '暂时无法确认后台任务是否结束，已阻止重复提交。'
        : '任务状态已核对；关闭窗口不会停止后台处理。')
    } catch { message.error('无法检查后台状态，请稍后重试。') }
    finally { setChecking(false) }
  }

  useEffect(() => {
    if (!open) return
    const timer = window.setInterval(() => {
      void fetchAnalysisQueue().then(body => {
        if (!body.ok) return
        setJobs(body.jobs || [])
        setSummary(body.summary || null)
        setDetail(current => current ? body.jobs?.find(row => row.run_id === current.run_id) || current : null)
      }).catch(() => { /* Manual status check remains available. */ })
    }, 5000)
    return () => window.clearInterval(timer)
  }, [open])

  return (
    <>
      <Modal
        title="AI 分析任务队列"
        open={open}
        onCancel={onClose}
        width={920}
        footer={[
          <Button key="refresh" onClick={reload} loading={loading}>
            刷新
          </Button>,
          <Button key="close" type="primary" onClick={onClose}>
            关闭
          </Button>,
        ]}
      >
        {summary ? (
          <p>
            <Text>
              活动 {summary.active} · 等待 {summary.pending} · 分析中 {summary.running} · 成功 {summary.succeeded} · 部分{' '}
              {summary.partial} · 失败 {summary.failed}
            </Text>
          </p>
        ) : null}
        <Space style={{ marginBottom: 12 }} wrap>
          <Select
            size="small"
            style={{ width: 120 }}
            value={statusFilter}
            onChange={setStatusFilter}
            options={[
              { value: 'ALL', label: '全部状态' },
              { value: 'PENDING', label: '等待' },
              { value: 'RUNNING', label: '分析中' },
              { value: 'SUCCEEDED', label: '成功' },
              { value: 'PARTIAL', label: '部分' },
              { value: 'FAILED', label: '失败' },
            ]}
          />
          <Select
            size="small"
            style={{ width: 140 }}
            value={errorFilter}
            onChange={setErrorFilter}
            options={[
              { value: 'ALL', label: '全部错误' },
              { value: '503', label: '503 / 过载' },
            ]}
          />
        </Space>
        <Table
          size="small"
          rowKey="run_id"
          loading={loading}
          pagination={{ pageSize: 10 }}
          dataSource={filteredJobs}
          onRow={(row) => ({
            onClick: () => { setDetail(row); setCheckNotice(null); setConfirmRetry(false); setRetryCheckedRun(null) },
            style: { cursor: 'pointer' },
          })}
          columns={[
            { title: '资料', dataIndex: 'source_title', ellipsis: true },
            { title: '状态', dataIndex: 'status', width: 88 },
            { title: '阶段', dataIndex: 'stage_label', ellipsis: true, width: 160 },
            {
              title: '模型',
              dataIndex: 'model_name',
              ellipsis: true,
              width: 180,
              render: (value: string, row: AnalysisQueueJob) => row.is_simulated ? `模拟测试 · ${value}` : value,
            },
            {
              title: '错误 / 历史提示',
              dataIndex: 'error_message',
              ellipsis: true,
              render: (value: string | null, row: AnalysisQueueJob) => value && ['SUCCEEDED', 'PARTIAL'].includes(row.status)
                ? `历史告警（任务现为${row.status}）：${value}`
                : value || '—',
            },
          ]}
        />
      </Modal>
      <Modal
        title="分析任务详情"
        open={open && detail != null}
        onCancel={() => setDetail(null)}
        footer={
          detail ? (
            <Space>
              <a href={`/?view=library&source=${encodeURIComponent(detail.source_id)}`}>
                查看资料
              </a>
              <Button loading={checking} onClick={() => void inspectTask()}>检查任务状态</Button>
              {detail.can_retry && retryCheckedRun === detail.run_id ? (
                <Button
                  type="primary"
                  loading={retrying}
                  onClick={() => setConfirmRetry(true)}
                >
                  重新分析
                </Button>
              ) : null}
              <Button onClick={() => setDetail(null)}>关闭</Button>
            </Space>
          ) : null
        }
      >
        {detail ? (
          <>
          {detail.slow ? <Alert type="warning" showIcon title="分析耗时较长" description="可以关闭窗口稍后查看。请检查任务状态，确认旧任务结束后再重试。" /> : null}
          {checkNotice ? <Alert type="info" showIcon title={checkNotice} /> : null}
          <Descriptions column={1} size="small">
            <Descriptions.Item label="已等待">{detail.elapsed_seconds ?? 0} 秒</Descriptions.Item>
            <Descriptions.Item label="资料">{detail.source_title}</Descriptions.Item>
            <Descriptions.Item label="Source ID">{detail.source_id}</Descriptions.Item>
            <Descriptions.Item label="Run ID">{detail.run_id}</Descriptions.Item>
            <Descriptions.Item label="状态">{detail.status}</Descriptions.Item>
            <Descriptions.Item label="阶段">{detail.stage_label}</Descriptions.Item>
            <Descriptions.Item label="模型">{detail.is_simulated ? `模拟测试（未调用真实模型） · ${detail.model_name}` : detail.model_name}</Descriptions.Item>
            <Descriptions.Item label={['SUCCEEDED', 'PARTIAL'].includes(detail.status) ? '历史告警' : '当前错误'}>{detail.error_message || '—'}</Descriptions.Item>
          </Descriptions>
          <Modal title="确认重新分析？" open={open && confirmRetry} onCancel={() => setConfirmRetry(false)}
            okText="确认并重新分析" cancelText="取消" confirmLoading={retrying}
            onOk={() => {
              if (retrying) return
              setRetrying(true)
              void retryAnalysisRun(detail.run_id).then(body => {
                if (!body.ok) message.error(body.message || '重新分析失败')
                else { message.success('已提交重新分析'); setConfirmRetry(false); setDetail(null); reload() }
              }).catch((error: Error) => message.error(error.message)).finally(() => setRetrying(false))
            }}>
            <Alert type="warning" showIcon title="重新分析可能消耗模型额度" description="后端会再次检查旧任务状态；已有活动任务时不会重复提交。取消不会发起模型请求。" />
          </Modal>
          </>
        ) : null}
      </Modal>
    </>
  )
}
