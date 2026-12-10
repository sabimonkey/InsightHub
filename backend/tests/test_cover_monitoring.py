import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services.cover import monitoring


@pytest.mark.parametrize('queue_status,error,expected', [
    ('failed', 'AbandonedJobError', 'WORKER_INTERRUPTED'),
    ('failed', 'JobTimeoutException', 'JOB_TIMEOUT'),
    ('finished', '', 'COVER_RESULT_MISSING'),
])
def test_only_confirmed_terminal_queue_states_finish_active_run(monkeypatch, queue_status, error, expected):
    run = SimpleNamespace(id=uuid.uuid4(), status='GENERATING', asset_id=None)
    session = Mock()
    monkeypatch.setattr(monitoring, 'inspect_cover_job', lambda *_: (queue_status, error))
    failure = Mock()
    monkeypatch.setattr(monitoring, 'mark_cover_failed', failure)
    assert monitoring.check_cover_run(session, run, connection=Mock()) == queue_status
    assert failure.call_args.args[2] == expected
    session.refresh.assert_called_once_with(run)


@pytest.mark.parametrize('status', ['started', 'queued', 'UNKNOWN'])
def test_running_or_unknown_task_never_becomes_retryable_by_age(monkeypatch, status):
    run = SimpleNamespace(id=uuid.uuid4(), status='GENERATING', asset_id=None)
    monkeypatch.setattr(monitoring, 'inspect_cover_job', lambda *_: (status, ''))
    session = Mock()
    assert monitoring.check_cover_run(session, run, connection=Mock()) == status
    session.execute.assert_not_called()
    session.commit.assert_not_called()


def test_queue_outage_does_not_enable_retry(monkeypatch):
    monkeypatch.setattr(monitoring, 'inspect_cover_job', Mock(side_effect=ConnectionError()))
    session = Mock()
    run = SimpleNamespace(id=uuid.uuid4(), status='GENERATING')
    assert monitoring.check_cover_run(session, run, connection=Mock()) == 'UNAVAILABLE'
    session.execute.assert_not_called()


def test_terminal_result_is_not_overwritten():
    session = Mock()
    assert monitoring.check_cover_run(session, SimpleNamespace(status='SUCCEEDED')) == 'TERMINAL'
    session.execute.assert_not_called()


def test_failure_update_is_conditional_and_preserves_saved_assets():
    session = Mock()
    monitoring.mark_cover_failed(session, uuid.uuid4(), 'JOB_TIMEOUT', 'timeout')
    statement = str(session.execute.call_args.args[0])
    assert 'status IN' in statement
    assert 'asset_id IS NULL' in statement
    session.commit.assert_called_once()
