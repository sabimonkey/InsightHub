import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { CoverQueueModal } from './CoverQueueModal'

vi.mock('../../api', () => ({
  fetchCoverQueue: vi.fn(async () => ({
    ok: true,
    jobs: [{ run_id: 'run-1', source_id: 'source-1', source_title: '失败配图资料', status: 'FAILED', stage: 'FAILED', terminal_success: false, is_active: false }],
  })),
  retryCoverRun: vi.fn(),
}))

it('links a failed cover task to its library card in the current tab', async () => {
  render(<CoverQueueModal open onClose={() => undefined} />)
  fireEvent.click(await screen.findByText('失败配图资料'))
  const link = await screen.findByRole('link', { name: '查看资料' })
  expect(link).toHaveAttribute('href', '/?view=library&source=source-1')
  expect(link).not.toHaveAttribute('target')
})
