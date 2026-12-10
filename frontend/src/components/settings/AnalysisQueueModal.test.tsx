import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AnalysisQueueModal } from './AnalysisQueueModal'

vi.mock('../../api', () => ({
  fetchAnalysisQueue: vi.fn(),
  checkAnalysisRun: vi.fn(),
  retryAnalysisRun: vi.fn(),
}))

import { fetchAnalysisQueue, checkAnalysisRun, retryAnalysisRun } from '../../api'

describe('AnalysisQueueModal', () => {
  afterEach(cleanup)
  beforeEach(() => {
    vi.mocked(fetchAnalysisQueue).mockResolvedValue({
      ok: true,
      summary: { active: 0, pending: 0, running: 0, succeeded: 1, partial: 0, failed: 0 },
      jobs: [{
        run_id: 'fake-run-1',
        source_id: 'source-1',
        source_title: 'Research source',
        status: 'SUCCEEDED',
        stage: 'SUCCEEDED',
        stage_label: '分析完成',
        provider_type: 'FAKE',
        model_name: 'fake-model',
        is_simulated: true,
        error_code: 'WORKER_NOT_CONSUMING',
        error_message: '后台任务长时间未开始',
        can_retry: false,
      }],
    })
  })

  it('labels fake output as simulated and a retained success error as historical', async () => {
    render(<AnalysisQueueModal open onClose={() => undefined} />)

    expect(await screen.findByText('模拟测试 · fake-model')).toBeInTheDocument()
    expect(screen.getByText('历史告警（任务现为SUCCEEDED）：后台任务长时间未开始')).toBeInTheDocument()

    fireEvent.click(screen.getByText('Research source'))
    await waitFor(() => expect(screen.getByText('模拟测试（未调用真实模型） · fake-model')).toBeInTheDocument())
    expect(screen.getByText('后台任务长时间未开始')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '重新分析' })).not.toBeInTheDocument()
    const link = screen.getByRole('link', { name: '查看资料' })
    expect(link).toHaveAttribute('href', '/?view=library&source=source-1')
    expect(link).not.toHaveAttribute('target')
  }, 15000)

  it('checks an interrupted run without calling a model and requires retry confirmation', async () => {
    vi.mocked(fetchAnalysisQueue).mockResolvedValue({ ok: true, jobs: [{ run_id: 'stuck-run', source_id: 'source-1', source_title: '卡住的分析', status: 'RUNNING', stage: 'CALLING_MODEL', stage_label: '分析中', model_name: 'glm', slow: true, elapsed_seconds: 700 }] })
    vi.mocked(checkAnalysisRun).mockResolvedValue({ ok: true, queue_status: 'failed', job: { status: 'FAILED', stage: 'FAILED', stage_label: '分析失败', can_retry: true, error_message: '任务中断' } })
    render(<AnalysisQueueModal open onClose={() => undefined} />)
    fireEvent.click(await screen.findByText('卡住的分析'))
    fireEvent.click(await screen.findByRole('button', { name: '检查任务状态' }))
    expect(await screen.findByRole('button', { name: '重新分析', exact: true })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '重新分析', exact: true }))
    expect(await screen.findByText('重新分析可能消耗模型额度')).toBeTruthy()
    expect(retryAnalysisRun).not.toHaveBeenCalled()
  })

  it('does not permit retry when backend status cannot be confirmed', async () => {
    vi.mocked(fetchAnalysisQueue).mockResolvedValue({ ok: true, jobs: [{ run_id: 'unknown-run', source_id: 'source-1', source_title: '未知任务', status: 'RUNNING', stage: 'CALLING_MODEL', stage_label: '分析中', model_name: 'glm' }] })
    vi.mocked(checkAnalysisRun).mockResolvedValue({ ok: true, queue_status: 'UNAVAILABLE', job: { status: 'RUNNING', can_retry: false } })
    render(<AnalysisQueueModal open onClose={() => undefined} />)
    fireEvent.click(await screen.findByText('未知任务'))
    fireEvent.click(await screen.findByRole('button', { name: '检查任务状态' }))
    expect(await screen.findByText('暂时无法确认后台任务是否结束，已阻止重复提交。')).toBeTruthy()
    expect(screen.queryByRole('button', { name: '重新分析', exact: true })).toBeNull()
    expect(retryAnalysisRun).not.toHaveBeenCalled()
  })
})
