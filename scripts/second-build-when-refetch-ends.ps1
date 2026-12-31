# Run the SECOND local synoptic tree build the moment the Wikidata refetch finishes.
#
# Emma, 2026-12-30: "build a local version of the synoptic tree that it has all these things joined in
# it, because of the fact that it, like, right now with the old Wikidata export, and then in the
# future, and then as soon as the current Wikidata export is finished, we then build it again locally
# as a part of our sorting things out and organizing things".
#
# The first build is done: out/merged.ged, 806,246,512 bytes, 2026-12-30 17:37 BCDT, whole corpus, and
# all 15 derived steps against a store index of 5,204 shards. The refetch has since passed 6,146
# shards, so that index is already behind the download and the second build is the one that matters.
#
# WHY A WATCHER AND NOT A CRON. The finish time is not knowable from outside: progress lives in
# out/wikidata/download-state.sqlite3, and **nothing may open that file** -- a read-only reader blocks
# the writer and killed the previous fetch at 03:49 on 2026-12-30. Shard counts cannot separate a
# rewritten shard from a new one. So rather than guess an hour, this waits on the process itself.
#
# It waits for PID 23344 to EXIT. It never signals it, never kills it, and never touches the state
# file. If the refetch is restarted under a new pid this watcher will fire early, so it checks the
# shard count has stopped moving as well before it starts the build.

param(
  [int]$RefetchPid = 23344,
  [int]$PollSeconds = 300
)

$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$env:PYTHONPATH = Join-Path $repo 'src'

$log = Join-Path $repo "out\second-build-watch.log"
function Say($m) {
  "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') BCDT  $m" | Tee-Object -FilePath $log -Append
}

Say "watching pid $RefetchPid; will build when it exits and the shards stop moving"

while ($true) {
  $alive = $null -ne (Get-Process -Id $RefetchPid -ErrorAction SilentlyContinue)
  if (-not $alive) { break }
  Start-Sleep -Seconds $PollSeconds
}
Say "pid $RefetchPid has exited"

# The process going does not prove the writing stopped: confirm the shard count is still for two polls.
$shards = @(Get-ChildItem (Join-Path $repo 'wikidata\items') -Filter *.jsonl.gz -ErrorAction SilentlyContinue).Count
while ($true) {
  Start-Sleep -Seconds $PollSeconds
  $now = @(Get-ChildItem (Join-Path $repo 'wikidata\items') -Filter *.jsonl.gz -ErrorAction SilentlyContinue).Count
  Say "shards $shards -> $now"
  if ($now -eq $shards) { break }
  $shards = $now
}
Say "shards settled at $shards; starting the second build"

# The index FIRST: this is what the first build had to skip, and skipping it is what failed step 4.
Say "=== genimerge wikidata-index ==="
& python -X utf8 -m genimerge wikidata-index *>&1 | Tee-Object -FilePath $log -Append
if ($LASTEXITCODE -ne 0) { Say "index FAILED, exit $LASTEXITCODE; not building against a missing store"; exit $LASTEXITCODE }

# Then the whole thing, merge included: the corpus has changed too (the Elizabeth export landed today),
# so --skip-merge would build a derived layer on a tree that is already behind.
Say "=== rebuild-everything.py --slim ==="
& python -X utf8 scripts/rebuild-everything.py --slim *>&1 | Tee-Object -FilePath $log -Append
$code = $LASTEXITCODE
Say "second build finished, exit $code"
if (Test-Path (Join-Path $repo 'out\merged.ged')) {
  $f = Get-Item (Join-Path $repo 'out\merged.ged')
  Say ("out/merged.ged: {0:N0} bytes, written {1}" -f $f.Length, $f.LastWriteTime)
}
exit $code
