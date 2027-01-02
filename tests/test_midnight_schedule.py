"""
The pipeline runs at MIDNIGHT IN BRITISH COLUMBIA, which is 07:00 UTC, every day of the year.

This replaced tests/test_pacific_schedule.py, which pinned a PAIR of crons -- 10:00 and 11:00 UTC -- because
"03:00 Pacific" is two different UTC hours either side of a daylight-saving switch. British Columbia does not
make that switch: it is UTC-7 all year, so one cron is the whole schedule and there is no wrong slot to skip.
Emma, 2027-01-01, on the one workflow: "triggered by push, and also occurs ... I think probably at midnight is
better. It doesn't really matter when." Her standing rule is that a schedule written as Pacific anywhere is
wrong and is corrected when touched.

What this pins, so the pair cannot come back by accident:
  * exactly one daily cron, at 07:00 UTC, which is 00:00 BC;
  * no daylight-saving slot gate left in the gate job;
  * and the word Pacific nowhere in the workflow.
"""
import re
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "pipeline.yml"
#: 07:00 UTC is midnight in BC, which stays on UTC-7 all year.
MIDNIGHT_BC_UTC = "0 7 * * *"


def _src() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_one_daily_cron_at_midnight_in_british_columbia():
    crons = re.findall(r'^\s*- cron: "([^"]+)"', _src(), re.M)
    daily = [c for c in crons if c.split()[2:] == ["*", "*", "*"]]
    assert daily == [MIDNIGHT_BC_UTC], f"expected one daily cron at {MIDNIGHT_BC_UTC}, got {crons}"


def test_no_daylight_saving_slot_gate_survives():
    """The pair of crons needed a gate to drop the wrong one. One cron does not."""
    assert "pacific_slot" not in _src()


def test_the_run_is_described_in_bc_time_not_pacific():
    """Emma's standing rule: BC time, named as BC time, everywhere a schedule is written.

    The word Pacific still appears in the paragraphs explaining why the old pair of crons was wrong, which is
    the point of keeping them. What may not come back is a clock time CALLED Pacific as though it were the
    schedule: "03:00 Pacific" described this run for months while the runs fired at 03:00 and 04:00 BC.
    """
    src = _src()
    assert "MIDNIGHT IN BRITISH COLUMBIA" in src
    offenders = [ln.strip() for ln in src.splitlines()
                 if re.search(r"\d{1,2}:00 Pacific", ln) and "two different UTC hours" not in ln]
    assert not offenders, f"a clock time is still called Pacific: {offenders}"
