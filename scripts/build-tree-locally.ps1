# Build the synoptic tree locally, over the WHOLE corpus, detached from any Claude session.
#
# Emma, 2026-12-30 ~17:00 BCDT: "we should probably, I would say right now, build a local version
# of the synoptic tree that it has all these things joined in it ... right now with the old
# Wikidata export, and then ... as soon as the current Wikidata export is finished, we then build
# it again locally".
# And just before: "We should actually be making the synoptic tree properly. I think I told the
# cheese session at one point to make the synoptic tree locally, but it just refused."
#
# WHY A SCRIPT AND NOT A TOOL CALL. The build runs for tens of minutes and must not die with the
# session that started it -- the same reason the Wikidata refetch was launched detached and
# survived. Started with:
#   Start-Process powershell -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',
#     'C:\Users\Emma\Documents\GitHub\inochi-no-michikyo\genealogy\scripts\build-tree-locally.ps1'
#     -WindowStyle Hidden
#
# WHAT IT DOES NOT DO:
#   * It does not set GENIMERGE_CORPUS_ONLY. That variable is set in tree.yml only, and it is why
#     the GitHub build has held 42,348 people from ten files since 2026-11-30 instead of the whole
#     corpus. Locally it is unset, so this reads everything.
#   * It does not run `genimerge wikidata-index`. The Wikidata refetch is rewriting
#     out/wikidata/items/*.jsonl.gz right now, so the index would be built from a moving target.
#     She asked for a build on the OLD Wikidata export now and another once the refetch finishes;
#     the index belongs to that second build.
#   * It never opens out/wikidata/download-state.sqlite3. A read-only reader blocks the writer and
#     killed the previous fetch at 03:49 on 2026-12-30.
#   * It commits nothing. She wants the committing done deliberately, with the old tree removed and
#     monthly versioning set up, not as a side effect of a build.

$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$log   = Join-Path $repo "out\local-tree-build-$stamp.log"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null

"=== local synoptic tree build, whole corpus ===" | Out-File -FilePath $log -Encoding utf8
"started  : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') BCDT"  | Out-File -FilePath $log -Append -Encoding utf8
"repo     : $repo"                                           | Out-File -FilePath $log -Append -Encoding utf8
"corpus   : WHOLE (GENIMERGE_CORPUS_ONLY deliberately unset)" | Out-File -FilePath $log -Append -Encoding utf8
"command  : python -X utf8 scripts/rebuild-everything.py --slim" | Out-File -FilePath $log -Append -Encoding utf8
""                                                           | Out-File -FilePath $log -Append -Encoding utf8

# --slim is why this fits at all: without it the merge peaks near 17 GB; with it, about 8.8 GB.
& python -X utf8 scripts/rebuild-everything.py --slim *>&1 | Tee-Object -FilePath $log -Append
$code = $LASTEXITCODE

"" | Out-File -FilePath $log -Append -Encoding utf8
"finished : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') BCDT, exit $code" | Out-File -FilePath $log -Append -Encoding utf8
if (Test-Path (Join-Path $repo 'out\merged.ged')) {
    $f = Get-Item (Join-Path $repo 'out\merged.ged')
    "out/merged.ged: {0:N0} bytes, written {1}" -f $f.Length, $f.LastWriteTime |
        Out-File -FilePath $log -Append -Encoding utf8
}
exit $code
