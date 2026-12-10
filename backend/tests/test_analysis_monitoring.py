import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.services.analysis import monitoring


@pytest.mark.parametrize('status,error,code', [
    ('failed', 'JobTimeoutException', 'ANALYSIS_TIMEOUT'),
    ('failed', 'AbandonedJobError', 'WORKER_INTERRUPTED'),
    ('stopped', '', 'WORKER_INTERRUPTED'),
    ('finished', '', 'ANALYSIS_RESULT_MISSING'),
])
def test_confirmed_queue_termination_uses_existing_failure_handler(monkeypatch, status, error, code):
    run = SimpleNamespace(id=uuid.uuid4(), status='RUNNING')
    failure = Mock()
    monkeypatch.setattr(monitoring, 'inspect_analysis_job', lambda *_: (status, error))
    monkeypatch.setattr(monitoring, 'fail_analysis_run', failure)
    assert monitoring.check_analysis_run(Mock(), run, connection=Mock()) == status
    assert failure.call_args.args[2] == code


@pytest.mark.parametrize('status', ['started', 'queued', 'UNKNOWN'])
def test_age_or_uncertain_state_does_not_fail_a_run(monkeypatch, status):
    monkeypatch.setattr(monitoring, 'inspect_analysis_job', lambda *_: (status, ''))
    session = Mock()
    assert monitoring.check_analysis_run(session, SimpleNamespace(id=uuid.uuid4(), status='RUNNING'), connection=Mock()) == status
    session.execute.assert_not_called()


def test_redis_outage_is_not_a_failure_confirmation(monkeypatch):
    monkeypatch.setattr(monitoring, 'inspect_analysis_job', Mock(side_effect=ConnectionError()))
    assert monitoring.check_analysis_run(Mock(), SimpleNamespace(status='RUNNING'), connection=Mock()) == 'UNAVAILABLE'


@pytest.mark.parametrize('state', ['SUCCEEDED', 'PARTIAL'])
def test_existing_terminal_success_is_preserved(state):
    session = Mock()
    assert monitoring.check_analysis_run(session, SimpleNamespace(status=state)) == 'TERMINAL'
    session.get.assert_not_called()


def test_saved_analysis_result_is_never_discarded():
    session = Mock()
    session.get.return_value = SimpleNamespace(id=uuid.uuid4(), status='RUNNING')
    session.scalar.return_value = uuid.uuid4()
    monitoring.fail_analysis_run(session, uuid.uuid4(), 'ANALYSIS_TIMEOUT', 'timeout')
    session.execute.assert_not_called()
    session.commit.assert_not_called()


def test_recovery_constructs_service_and_reuses_failure_method_without_model_call(monkeypatch):
    from app.services.analysis.service import AnalysisService

    run = SimpleNamespace(id=uuid.uuid4(), status='RUNNING')
    session = Mock()
    session.get.return_value = run
    session.scalar.return_value = None
    fail = Mock()
    monkeypatch.setattr(AnalysisService, '_fail', fail)
    monitoring.fail_analysis_run(session, run.id, 'ANALYSIS_TIMEOUT', 'timeout')
    fail.assert_called_once_with(run, 'ANALYSIS_TIMEOUT', 'timeout')


@pytest.mark.parametrize('can_retry,confirmed', [(False, True), (True, False)])
def test_retry_requires_terminal_check_and_explicit_confirmation(monkeypatch, can_retry, confirmed):
    from app.api import analysis

    monkeypatch.setattr(analysis, 'analysis_run_check', lambda *_: {'ok': True, 'job': {'can_retry': can_retry}})
    service = Mock()
    result = analysis.analysis_run_retry(uuid.uuid4(), analysis.AnalysisRetryRequest(confirm_send=confirmed), Mock(), service)
    assert result['ok'] is False
    service.start.assert_not_called()


def test_source_submission_is_locked_before_rejecting_duplicate_active_run():
    from app.services.analysis.service import AnalysisService, AnalysisError

    session = Mock()
    session.scalar.return_value = SimpleNamespace(status='RUNNING')
    from app.core.config import get_settings
    service = AnalysisService(session, inline=False, settings=get_settings())
    with pytest.raises(AnalysisError) as error:
        service.start(uuid.uuid4())
    assert error.value.code == 'ANALYSIS_ALREADY_RUNNING'
    assert 'FOR UPDATE' in str(session.execute.call_args.args[0])
    session.add.assert_not_called()
