"""The scheduled pipeline run starts at 03:00 Pacific (Emma, 2026-11-29; it was 06:00 and 18:00 from 2026-09-26).

GitHub cron is UTC and ignores daylight saving, so the workflow schedules both UTC slots and
a one-line `pacific_slot` keeps the one that is 03:00 Pacific on the day. This runs
that line with bash on both sides of the November and March switches.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
WORKFLOWS = ["pipeline.yml"]  # wikidata-edits.yml is gone
SLOTS = {"0 10 * * *", "0 11 * * *"}
FN = re.compile(r"^\s*(pacific_slot\(\) \{.*\})\s*$", re.M)


def _src(name):
    return (REPO / ".github" / "workflows" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", WORKFLOWS)
def test_both_utc_slots_are_scheduled_and_gated(name):
    crons = re.findall(r'^\s*- cron: "([^"]+)"', _src(name), re.M)
    assert sorted(crons) == sorted(SLOTS)
    assert len(FN.findall(_src(name))) == 1
    assert '! pacific_slot "${{ github.event.schedule }}"' in _src(name)


# (UTC instant the cron fires, cron, runs?)
CASES = [
    ("2026-09-28 10:05:00", "0 10 * * *", True),    # 03:05 PDT
    ("2026-09-28 11:00:00", "0 11 * * *", False),   # 04:00 PDT
    ("2026-09-28 11:40:00", "0 10 * * *", True),    # a late start still runs
    ("2026-11-02 11:00:00", "0 11 * * *", True),    # 03:00 PST
    ("2026-11-02 10:00:00", "0 10 * * *", False),   # 02:00 PST
    ("2026-12-05 11:00:00", "0 11 * * *", True),    # PST in December
    ("2027-03-15 10:00:00", "0 10 * * *", True),    # PDT again
    ("2027-03-15 11:00:00", "0 11 * * *", False),
]


@pytest.mark.skipif(not shutil.which("bash"), reason="bash is not installed")
@pytest.mark.parametrize("name", WORKFLOWS)
@pytest.mark.parametrize("instant,cron,runs", CASES)
def test_both_sides_of_the_switch(name, instant, cron, runs):
    fn = FN.search(_src(name)).group(1)
    now = subprocess.run(["date", "-u", "-d", instant + " UTC", "+%s"],
                         capture_output=True, text=True, check=True).stdout.strip()
    rc = subprocess.run(["bash", "-c", f'{fn}\npacific_slot "{cron}"'],
                        env={"NOW": now, "PATH": "/usr/bin:/bin"}).returncode
    assert (rc == 0) == runs
