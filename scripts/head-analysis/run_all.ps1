# Full read-only analysis of the Meshy head GLBs (Issue #1).
#
#   .\run_all.ps1 -Instance <instance_short from `meshy-dcc list`>
#
# Outputs go outside the repository. The source GLBs are never written to.
param(
    [Parameter(Mandatory = $true)][string]$Instance,
    [string]$Model = 'head-meshy75-multiview-v01',
    [string]$RawDir = (Join-Path $PSScriptRoot '..\..\assets\raw'),
    [string]$OutDir = (Join-Path $HOME "portfolio-assets\analysis\$Model"),
    [string]$Reference = (Join-Path $PSScriptRoot '..\..\assets\references\character\head-front.png'),
    [switch]$SkipHighSelfIntersect
)
$ErrorActionPreference = 'Stop'
function Convert-Slash([string]$p) { $p -replace '\\', '/' }
function Invoke-Bpy([string]$Script, $Cfg, [string]$Out = '', [int]$Timeout = 900) {
    $json = $Cfg | ConvertTo-Json -Compress -Depth 6
    & (Join-Path $PSScriptRoot 'run_in_blender.ps1') -Instance $Instance -Script $Script -ConfigJson $json -Out $Out -TimeoutSecs $Timeout -Quiet
}

$raw = Convert-Slash (Resolve-Path $RawDir).Path
$high = "$raw/$Model-high.glb"
$low = "$raw/$Model-low.glb"
New-Item -ItemType Directory -Force $OutDir | Out-Null
$out = Convert-Slash (Resolve-Path $OutDir).Path
$ren = "$out/renders"

# 1. container level (no Blender scene needed; uses Blender's bundled Python)
$blender = (Get-Process blender -ErrorAction SilentlyContinue | Select-Object -First 1).Path
if (-not $blender) { throw 'Blender is not running' }
$py = Get-ChildItem (Split-Path $blender) -Recurse -Filter python.exe | Select-Object -First 1 -ExpandProperty FullName
foreach ($v in 'high', 'low') {
    & $py -I (Join-Path $PSScriptRoot 'inspect_glb.py') "$raw/$Model-$v.glb" --out "$out/glb-$v.json" --extract-images "$out/textures" | Out-Null
}

# 2. import into separate scenes
Invoke-Bpy 'setup_scenes.py' @{ high = $high; low = $low }

# 3. mesh structure
Invoke-Bpy 'analyze_mesh.py' @{ object = 'head_low'; self_intersect = $true; self_intersect_slabs = 4 } "$out/mesh-low.json"
Invoke-Bpy 'analyze_mesh.py' @{ object = 'head_high'; self_intersect = (-not $SkipHighSelfIntersect) } "$out/mesh-high.json" 1800

# 4. eyes and head pose
$eyes = @{ char_right = @(-0.23, -0.07); char_left = @(0.26, -0.05) }
Invoke-Bpy 'analyze_eyes_pose.py' @{ object = 'head_high'; eyes = $eyes } "$out/eyes-pose-high.json"

# 5. renders
function Invoke-HeadRender($Obj, $Prefix, $Modes, $Views, $Center = @(0, 0, 0), $Scale = 2.1, $Res = 1000) {
    Invoke-Bpy 'render_views.py' @{ object = $Obj; outdir = $ren; prefix = $Prefix; views = $Views; modes = $Modes; res = @($Res, $Res); center = $Center; ortho_scale = $Scale }
}
$views = @('front', 'back', 'char_left', 'char_right', 'q_front_left', 'q_front_right', 'q_back_left', 'top')
Invoke-HeadRender 'head_low' 'low' @('solid', 'flat', 'flatwire', 'material') $views
Invoke-HeadRender 'head_high' 'high' @('solid', 'flat', 'wire', 'material') $views
$eyeC = @(0.015, 0, -0.06)
Invoke-HeadRender 'head_high' 'eyes_high' @('solid', 'wire') @('front', 'front_up30', 'front_down30', 'q_front_left', 'q_front_right') $eyeC 0.8 1200
Invoke-HeadRender 'head_low' 'eyes_low' @('material', 'flat', 'flatwire') @('front', 'q_front_left', 'q_front_right') $eyeC 0.8 1200
Invoke-HeadRender 'head_high' 'eyeR_high' @('solid', 'wire') @('front') @(-0.23, 0, -0.07) 0.3 1200
Invoke-HeadRender 'head_high' 'eyeL_high' @('solid', 'wire') @('front') @(0.26, 0, -0.05) 0.3 1200
Invoke-HeadRender 'head_low' 'eyeR_low' @('flatwire', 'material') @('front') @(-0.23, 0, -0.07) 0.3 1200
Invoke-HeadRender 'head_low' 'eyeL_low' @('flatwire', 'material') @('front') @(0.26, 0, -0.05) 0.3 1200
$mouthC = @(0.02, 0, -0.5)
Invoke-HeadRender 'head_high' 'mouth_high' @('solid') @('front', 'char_left', 'q_front_left') $mouthC 0.7 1200
Invoke-HeadRender 'head_low' 'mouth_low' @('material', 'flatwire') @('front', 'q_front_left') $mouthC 0.7 1200
$browC = @(0.015, 0, 0.08)
Invoke-HeadRender 'head_high' 'brow_high' @('solid') @('front', 'front_down30', 'q_front_left') $browC 0.8 1200
Invoke-HeadRender 'head_low' 'brow_low' @('material', 'flatwire') @('front') $browC 0.8 1200

# 6. contact sheets
$rows = @()
foreach ($m in 'high_solid', 'high_flat', 'low_material', 'low_solid', 'low_flat', 'low_flatwire') {
    $rows += , @($views[0..5] | ForEach-Object { "$ren/${m}_$_.png" })
}
Invoke-Bpy 'contact_sheet.py' @{ rows = $rows; out = "$ren/sheet_overview.png"; cell = @(420, 420) }
$rows = @(
    @("$ren/eyes_high_solid_front.png", "$ren/eyes_low_material_front.png", "$ren/eyes_low_flatwire_front.png"),
    @("$ren/eyeR_high_solid_front.png", "$ren/eyeL_high_solid_front.png", "$ren/eyeR_high_wire_front.png"),
    @("$ren/eyeR_low_flatwire_front.png", "$ren/eyeL_low_flatwire_front.png", "$ren/eyeR_low_material_front.png")
)
Invoke-Bpy 'contact_sheet.py' @{ rows = $rows; out = "$ren/sheet_eyes.png"; cell = @(640, 640) }
$rows = @(
    @("$ren/mouth_high_solid_front.png", "$ren/mouth_high_solid_char_left.png", "$ren/mouth_low_material_front.png", "$ren/mouth_low_flatwire_front.png"),
    @("$ren/brow_high_solid_front.png", "$ren/brow_high_solid_front_down30.png", "$ren/brow_low_material_front.png", "$ren/brow_low_flatwire_front.png")
)
Invoke-Bpy 'contact_sheet.py' @{ rows = $rows; out = "$ren/sheet_mouth_brow.png"; cell = @(560, 560) }

# 7. iris position in the 2D front reference
$ref = Convert-Slash (Resolve-Path $Reference).Path
& (Join-Path $PSScriptRoot 'run_in_blender.ps1') -Instance $Instance -Script 'crop_image.py' -Out "$out/refeye-imgleft.json" -Quiet -ConfigJson (@{ src = $ref; box = @(165, 410, 285, 465); scale = 8; out = "$ren/refeye_imgleft.png" } | ConvertTo-Json -Compress)
& (Join-Path $PSScriptRoot 'run_in_blender.ps1') -Instance $Instance -Script 'crop_image.py' -Out "$out/refeye-imgright.json" -Quiet -ConfigJson (@{ src = $ref; box = @(355, 400, 475, 455); scale = 8; out = "$ren/refeye_imgright.png" } | ConvertTo-Json -Compress)

"Done. Outputs: $out"
