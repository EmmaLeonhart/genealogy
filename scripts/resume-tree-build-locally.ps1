# Resume the local synoptic tree build after the merge succeeded and step 4 failed.
#
# WHAT HAPPENED. build-tree-locally.ps1 merged the whole corpus successfully --
# out/merged.ged, 806,246,512 bytes at 17:37 BCDT on 2026-12-30, against 721,032,281 bytes dated
# 9 October -- and then stopped at step 4 of 16, "display names", with:
#
#     FileNotFoundError: no store index at out\wikidata\store-index.sqlite3
#         - run `genimerge wikidata-index` first
#
# That is a direct consequence of build-tree-locally.ps1 skipping `genimerge wikidata-index` on the
# grounds that the Wikidata refetch (PID 23344) is rewriting out/wikidata/items/*.jsonl.gz. The
# reasoning was sound about the shards and wrong about the consequence: steps 4 to 16 all read the
# store through genimerge.wikistore, so skipping the index does not skip the Wikidata dependency, it
# just moves the failure to the first step that needs it.
#
# WHY IT IS SAFE TO BUILD THE INDEX NOW, checked rather than assumed:
#   * The index is out/wikidata/store-index.sqlite3. The file nothing may open is
#     out/wikidata/download-state.sqlite3 -- a different file. A mode=ro reader on the DOWNLOAD STATE
#     blocks the writer and killed the previous fetch at 03:49 today. This touches the store index
#     only, and wikistore.py opens even that read-only (line 248, `?mode=ro`).
#   * The shards are read, never written. A read racing a rewrite yields a mixture of old and
#     refreshed items, which is precisely what Emma asked this build to be: "right now with the old
#     Wikidata export, and then ... as soon as the current Wikidata export is finished, we then build
#     it again locally" (2026-12-30).
#
# --skip-merge reuses the merged.ged already built. Rebuilding it would throw away 58 minutes of work
# and re-read 6.5 GB of corpus for a file that is already correct.

$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

# `python -m genimerge` needs the package on the path. rebuild-everything.py arranges this for its
# own steps, so the merge ran without it and the first direct -m call did not: the first attempt died
# with "No module named genimerge". genealogy/CLAUDE.md gives the invocation as
# `PYTHONPATH=src python -m genimerge`.
$env:PYTHONPATH = Join-Path $repo 'src'

$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$log   = Join-Path $repo "out\local-tree-resume-$stamp.log"

"=== resume: wikidata-index, then the derived layer on the new tree ===" | Out-File $log -Encoding utf8
"started : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') BCDT" | Out-File $log -Append -Encoding utf8
$m = Get-Item (Join-Path $repo 'out\merged.ged')
"tree    : {0:N0} bytes, written {1}" -f $m.Length, $m.LastWriteTime | Out-File $log -Append -Encoding utf8
"" | Out-File $log -Append -Encoding utf8

"=== [1/2] genimerge wikidata-index ===" | Out-File $log -Append -Encoding utf8
& python -X utf8 -m genimerge wikidata-index *>&1 | Tee-Object -FilePath $log -Append
$code = $LASTEXITCODE
if ($code -ne 0) {
    "index FAILED, exit $code. Not running the derived layer against a missing store." |
        Out-File $log -Append -Encoding utf8
    exit $code
}

"" | Out-File $log -Append -Encoding utf8
"=== [2/2] rebuild-everything.py --skip-merge ===" | Out-File $log -Append -Encoding utf8
& python -X utf8 scripts/rebuild-everything.py --skip-merge *>&1 | Tee-Object -FilePath $log -Append
$code = $LASTEXITCODE

"" | Out-File $log -Append -Encoding utf8
"finished: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') BCDT, exit $code" | Out-File $log -Append -Encoding utf8
exit $code
