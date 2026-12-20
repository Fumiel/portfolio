# Run one of the bpy scripts in this folder inside a live Blender through Meshy DCC Core.
#
#   .\run_in_blender.ps1 -Instance e122e987 -Script setup_scenes.py -ConfigJson '{"high":"...","low":"..."}'
#
# The script receives the config as the global CFG and should leave its result in the
# global RESULT (JSON-serialisable). The result is printed and optionally written to -Out.
param(
    [Parameter(Mandatory = $true)][string]$Instance,
    [Parameter(Mandatory = $true)][string]$Script,
    [string]$ConfigJson = '{}',
    [string]$Out = '',
    [int]$TimeoutSecs = 600,
    [switch]$Quiet
)
$ErrorActionPreference = 'Stop'
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot $Script)).Path
$code = @'
import json, runpy, io, contextlib
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    _g = runpy.run_path(script_path, init_globals={"CFG": json.loads(config_json)})
_r = json.dumps(_g.get("RESULT"), ensure_ascii=False, indent=1)
if out_path:
    with open(out_path, "w", encoding="utf-8") as _f:
        _f.write(_r)
result = _r if len(_r) < 60000 else _r[:60000] + "...(truncated, see out file)"
'@
$payload = @{ code = $code; context = @{ script_path = $scriptPath; config_json = $ConfigJson; out_path = $Out } }
$tmp = [System.IO.Path]::GetTempFileName()
try {
    [System.IO.File]::WriteAllText($tmp, ($payload | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))
    $raw = meshy-dcc --non-interactive --output json call "blender.$Instance.blender_scripting__execute_python" --json-file $tmp --timeout-secs $TimeoutSecs
    $j = ($raw | Out-String) | ConvertFrom-Json
    if ($j.output.success) {
        if (-not $Quiet) { $j.output.context.result }
        "OK request_id=$($j.request_id)"
    } else {
        $raw
    }
} finally {
    Remove-Item $tmp -ErrorAction SilentlyContinue
}
