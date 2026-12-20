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

## Avatar Studio を開く（Windows）

Issue #1 の頭部モデル専用のローカル検証ページです。セットアップ済みの PC では、エクスプローラーでこのフォルダの **studio.cmd をダブルクリック**します。PowerShell でも起動できます。

```powershell
Set-Location "$HOME\AppDev\portfolio"
.\studio.cmd
```

1. 黒いウィンドウは開いたままにします。ブラウザが開かなければ [http://127.0.0.1:5173/](http://127.0.0.1:5173/) にアクセスします。既に起動中なら同じ URL を使います。
2. 「GLB を開く」を押し、ファイル名欄に次の行を貼り付けて開きます。ドラッグ＆ドロップも使えます。

   ```text
   %USERPROFILE%\portfolio-assets\analysis\head-brows02\B_brows_wide.glb
   ```

3. 「驚き」で「目を見開く」を切り替え、「動き」で頭を回し、「照明」で髪の粗さを調整してみてください。「正面」は追従と角度を解除します。「リセット」は表情、照明、ズームを含む初期状態に戻します。
4. 終了時はサーバーのウィンドウで Ctrl+C を押します。終了確認が出たら Y と Enter を押します。再読み込み時はモデルの再選択が必要です。

## 別の PC で初めて準備する場合

Node.js 24 LTS（検証版 24.24.0）と WebGL 2 対応ブラウザを用意し、リポジトリのフォルダで次を実行します。モデルは Git に含まれません。

```powershell
npm.cmd install -g pnpm@12.30.1
pnpm.cmd install --frozen-lockfile
pnpm.cmd dev
```

## 開発・テスト

セットアップ済みの PC でコマンドを個別に使う場合は、次の先頭行で現在の PowerShell だけにローカルツールを追加します。

```powershell
$env:Path = "$PWD\.local\node-v24.24.0-win-x64;$PWD\.local\node_modules\.bin;$env:Path"
pnpm.cmd lint
pnpm.cmd test
pnpm.cmd build
pnpm.cmd exec playwright install chromium --only-shell
pnpm.cmd e2e
```

通常の E2E はメモリ上で生成した最小 GLB を使います。採用モデルがある場合のみ、次の追加検証ができます。

```powershell
$env:AVATAR_GLB = "$HOME\portfolio-assets\analysis\head-brows02\B_brows_wide.glb"
pnpm.cmd e2e
Remove-Item Env:AVATAR_GLB
```

画像は `.local/review/`、録画は `test-results/` に生成されます。後者は次のテストで消えるため必要なら非公開の場所に保存してください。どちらも共有・コミットしないでください。

[構成・制御仕様・検証結果・本番移植手順](docs/avatar-studio.md)
