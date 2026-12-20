# head-analysis

Issue #1 の頭部モデル（Meshy 生成 GLB）を**読み取り専用**で調査するためのスクリプト群。
元の GLB は変更・上書きしない。出力（JSON・レンダリング画像・抽出テクスチャ）は
リポジトリ外（既定: `%USERPROFILE%\portfolio-assets\analysis\<モデル名>\`）に書き出す。

## 前提

- Windows、Blender 4.5 LTS（GUI を起動しておく。ワイヤーフレーム画像はビューポート描画を使うため）
- Meshy DCC Core（`meshy-dcc` CLI）と Blender コネクタ
- システムの Python は不要（`inspect_glb.py` は Blender 同梱の Python で実行できる）
- GLB は `assets/raw/`（`.gitignore` 済み）に置く

## 一括実行

```powershell
meshy-dcc --non-interactive --output json list   # instance_short を確認
.\scripts\head-analysis\run_all.ps1 -Instance <instance_short>
```

## スクリプト

| ファイル | 実行環境 | 内容 |
| --- | --- | --- |
| `inspect_glb.py` | 素の Python（標準ライブラリのみ） | GLB のサイズ、SHA-256、ノード階層、メッシュ/プリミティブ、頂点属性、マテリアル、埋め込み画像。`--extract-images` で画像を抽出 |
| `setup_scenes.py` | Blender | 高品質版を `HEAD_HIGH`、ローポリ版を `HEAD_LOW` シーンへ別々にインポート |
| `analyze_mesh.py` | Blender | 頂点/面数、スケール、UV、マテリアル、連結成分、境界（穴）、非多様体、法線の向き、縮退面、二面角分布、平面ファセット数、自己交差 |
| `analyze_eyes_pose.py` | Blender | 眼球の盛り上がりへの球面フィット、目の開口の向き、顔の左右対称面（頭部の傾き） |
| `render_views.py` | Blender（GUI） | 正投影の比較画像。`solid` / `flat` / `wire` / `flatwire` / `material` |
| `contact_sheet.py` | Blender | PNG をタイル状に並べた比較シートを作成 |
| `crop_image.py` | Blender | 画像の一部を拡大し、暗部/白部の列プロファイルを出力（参照画像の黒目位置の計測用） |
| `run_in_blender.ps1` | PowerShell | 上記 bpy スクリプトを Meshy DCC Core 経由で起動中の Blender 内で実行 |
| `run_all.ps1` | PowerShell | 全工程を順に実行 |
| `eye_rig.py` | Blender（バックグラウンド） | B案のコピーから左右独立の眼球付きモデルを作り、検証・比較画像・動画を出力。原本とB案は読み取りのみ。手順は `docs/head-eyes.md` |
| `eye_calibrate.py` | Blender（バックグラウンド） | `eye_rig.py` の出力を読み、基準視線の補正候補の比較と補正版モデルの作成・検証・動画出力を行う。手順は `docs/head-eyes-calibration.md` |
| `eye_blink.py` | Blender（バックグラウンド） | `eye_calibrate.py` の出力を読み、まばたきとまぶた追従のシェイプキーを加えたモデルの作成・検証・一覧画像・動画出力を行う。手順は `docs/head-blink.md` |
| `material_gloss.py` | Blender（バックグラウンド） | GLBを読み取り専用で並べ、マテリアルの粗さだけを変えた比較画像と回転動画を出力。手順は `docs/head-material-gloss.md` |
| `face_brows.py` | Blender（バックグラウンド） | `eye_blink.py` の出力を読み、髪・肌・眼球のマテリアル分割と粗さの反映、眉のシェイプキーの追加、検証・一覧画像・動画出力を行う。手順は `docs/head-brows.md` |
| `brow_range.py` | Blender（バックグラウンド） | `face_brows.py` の手順で眉の可動域を広げたモデルを作り、現在のモデルとの比較画像・比較動画を出力。手順は `docs/head-brows-range.md` |

bpy スクリプトは設定をグローバル変数 `CFG`（dict）で受け取り、結果を `RESULT` に残す。
ヘッドレスで動かす場合は `blender -b --python <script> -- '<CFG の JSON>'` でも設定を渡せる
（`render_views.py` を除く）。

## 座標の約束

glTF（Y-up、+Z 前方）を Blender が Z-up に変換して読み込むため、Blender 上では
**顔の正面 = -Y、上 = +Z、キャラクターの左 = +X**。
