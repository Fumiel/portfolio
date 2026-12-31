# Portfolio

> Still learning. Still building. Still becoming.

An interactive portfolio inhabited by my digital alter ego.

## Concept

A low-poly floating character builds and inhabits a world that reflects my research, projects, and interests. Rather than simply presenting a static collection of achievements, the site invites visitors to witness an evolving, interactive space.

The character is an inhabitant of the site, not merely a mascot or an interface. It should have a recognizable personality, act independently of visitors, and occasionally surprise them.

## Development direction

- Create an original low-poly 3D head and expressive animations.
- Develop scroll-connected scenes in which the character constructs and interacts with the environment.
- Introduce reactive and autonomous behavior through a programmatic action system.
- Explore LLM-driven decision-making as a future extension, with controlled actions and separation from factual portfolio content.
- Keep portfolio information accessible independently of the interactive experience.

## リポジトリの構成

|場所|内容|
|---|---|
|`apps/site`|サイト本体（開発中、文言はすべて仮）|
|`apps/studio`|Avatar Studio。頭部モデルのローカル検証ページ|
|`packages/avatar`|両方で使う頭部の読込・制約・表情・描画|
|`packages/content`|人物・作品の共通データ。[編集方法と公開前検査](packages/content/README.md)（現在はすべて架空）|
|`packages/behavior`|今後の実装先（説明のみ）|

依存関係、以前のパスとの対応、検証記録は [ワークスペースの構成](docs/workspace.md) にあります。

## Avatar Studio を開く（Windows）

Issue #1 の頭部モデル専用のローカル検証ページです。セットアップ済みの PC では、エクスプローラーでこのフォルダの **studio.cmd をダブルクリック**します。PowerShell でも起動できます。

```powershell
Set-Location "$HOME\AppDev\portfolio"
.\studio.cmd
```

1. 黒いウィンドウは開いたままにします。ブラウザが開かなければ [http://127.0.0.1:5173/](http://127.0.0.1:5173/) にアクセスします。既に起動中なら同じ URL を使います。
2. 「GLB を開く」を押し、ファイル名欄に次の行を貼り付けて開きます。ドラッグ＆ドロップも使えます。

   ```text
   %USERPROFILE%\portfolio-assets\analysis\head-mouth02\B_mouth_jaw.glb
   ```

3. 「表情」で「大笑い」「得意げ」「あくび」を試します。「あくびを再生」で約3秒の動作を確認できます。下にスクロールし「モーフ調整」の「口・顎」を開くと、7つのスライダーと口角の左右連動を使えます。旧版 B_brows_wide では口・顎が非対応と表示されます。「驚き」で「目を見開く」を切り替え、「動き」で頭を回し、「照明」で髪の粗さを調整してみてください。「正面」は追従と角度を解除します。「リセット」は表情、照明、ズームを含む初期状態に戻します。
4. 終了時はサーバーのウィンドウで Ctrl+C を押します。終了確認が出たら Y と Enter を押します。再読み込み時はモデルの再選択が必要です。

## 別の PC で初めて準備する場合

Node.js 24 LTS（検証版 24.24.0）と WebGL 2 対応ブラウザを用意し、リポジトリのフォルダで次を実行します。モデルは Git に含まれません。

```powershell
npm.cmd install -g pnpm@12.30.1
pnpm.cmd install --frozen-lockfile
pnpm.cmd dev
```

`pnpm.cmd dev` は Studio を開きます。サイトは `pnpm.cmd dev:site` で起動し、[http://127.0.0.1:4321/](http://127.0.0.1:4321/) で確認します。頭部は開発専用の [/dev/avatar](http://127.0.0.1:4321/dev/avatar) で動かせます。実モデルがなくても灰色の代替形状が表示されます（[実モデルの使い方](docs/model-loading.md)）。

## 開発・テスト

セットアップ済みの PC でコマンドを個別に使う場合は、次の先頭行で現在の PowerShell だけにローカルツールを追加します。

```powershell
$env:Path = "$PWD\.local\node-v24.24.0-win-x64;$PWD\.local\node_modules\.bin;$env:Path"
pnpm.cmd lint
pnpm.cmd typecheck
pnpm.cmd test
pnpm.cmd build
pnpm.cmd exec playwright install chromium --only-shell
pnpm.cmd e2e
```

`build` と `e2e` は Studio とサイトの両方が対象です。片方だけなら `build:studio`・`build:site`・`e2e:studio`・`e2e:site` を使います。

通常の E2E はメモリ上で生成した最小 GLB と代替形状を使います。採用モデルがある場合のみ、次の追加検証ができます。

```powershell
$env:AVATAR_FINAL = "$HOME\portfolio-assets\analysis\head-mouth02\B_mouth_jaw.glb"
$env:AVATAR_GLB = "$HOME\portfolio-assets\analysis\head-brows02\B_brows_wide.glb"
pnpm.cmd e2e:studio --fully-parallel --workers=4
Remove-Item Env:AVATAR_GLB, Env:AVATAR_FINAL
```

テストは互いに独立していて、上の例では4件ずつ並列に実行します。失敗が続く場合は `--workers=1` にしてください。新旧を両方指定するとモデル交換と解放も確認します。画像は `.local/final/` と `.local/legacy-review/`、実行前に `$env:AVATAR_VIDEO = "1"` を設定すると録画も `apps/studio/test-results/` に生成されます。後者は次のテストで消えるため必要なら非公開の場所に保存してください。どちらも共有・コミットしないでください。

[頭部モデルの読込と代替形状](docs/model-loading.md) · [最終 E 案の仕様、実 GPU 計測と本人レビュー手順](docs/avatar-final.md) · [構成・制御仕様・検証結果・本番移植手順](docs/avatar-studio.md)
