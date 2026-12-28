from __future__ import annotations

from app.workers.settings import WorkerSettings


def test_weekly_period_bonus_cron_schedule() -> None:
    job = next(
        cron_job
        for cron_job in WorkerSettings.cron_jobs
        if cron_job.coroutine.__name__ == "weekly_period_bonus"
    )
    assert job.weekday == 0
    assert job.hour == 0
    assert job.minute == 0


def test_monthly_period_bonus_cron_schedule() -> None:
    job = next(
        cron_job
        for cron_job in WorkerSettings.cron_jobs
        if cron_job.coroutine.__name__ == "monthly_period_bonus"
    )
    assert job.day == 28
    assert job.hour == 0
    assert job.minute == 0
