# ワークスペースの構成（Issue #7）

[起動手順](../README.md) · [Studio の構成](avatar-studio.md) · [最終モデルの仕様](avatar-final.md)

## 構成と依存の向き

```text
apps/studio        表情・照明・動作のローカル検証（Vite、ポート 5173）
apps/site          サイト本体（Astro + React、ポート 4321）
packages/avatar    モデル読込・制約・表情・Avatar・Lighting・設定
packages/behavior  Issue #2 の実装先（README のみ）
packages/content   人物・作品の共通データと公開前検査（#11）
config/            両方の開発サーバーで使う配信除外と重複防止の設定
```

- `apps/*` は `packages/*` を利用する。逆方向と、アプリ間の参照はしない。
- `packages/avatar` は Studio の UI・Zustand ストア・CSS を知らない。設定は `getSettings` と `pointer` で受け取る。
- `packages/avatar` は事前ビルドせず、TypeScript のソースを `exports` で公開する。変更は両アプリの開発サーバーとビルドにそのまま反映される。計算だけ必要なら `@portfolio/avatar/control` などを個別に読み込み、Three.js を含めずに済む。
- React・Three.js・React Three Fiber は `packages/avatar` の peerDependencies とし、版は `pnpm-workspace.yaml` の catalog で1か所に固定する。Vite の `dedupe` でも二重読込を防ぐ。
- サイトは Astro + React で始めた。最終採否は #9 の往復試作で決める。

## 以前のパスとコマンドの対応

|以前|現在|
|---|---|
|`src/avatar/*`|`packages/avatar/src/*`（`@portfolio/avatar/...`）|
|`src/main.tsx`、`Panel.tsx`、`Preview.tsx`、`store.ts`、`style.css`、`ui/`|`apps/studio/src/`|
|`index.html`、`vite.config.ts`、`playwright.config.ts`、`tests/`|`apps/studio/`|
|`scripts/measure-avatar.cjs`|`apps/studio/scripts/measure-avatar.cjs`（`pnpm --filter @portfolio/studio measure`）|
|`dist/`、`test-results/`|`apps/studio/dist/`、`apps/studio/test-results/`（サイトは `apps/site/` 以下）|
|`.local/final/`、`.local/legacy-review/`|変更なし（リポジトリ直下）|
|`tsconfig.json`|`tsconfig.base.json` と各パッケージの `tsconfig.json`|

|コマンド（ルートで実行）|内容|
|---|---|
|`pnpm dev`、`pnpm dev:studio`|Studio を起動（`studio.cmd` も同じ）|
|`pnpm dev:site`|サイトを起動|
|`pnpm build:studio`、`pnpm build:site`|個別に型検査とビルド|
|`pnpm build`|両方をビルドし、出力物を検査（`check:dist`）|
|`pnpm check:release`、`pnpm build:release`|仮データと未入力が残っていれば止まる公開用の検査とビルド（[詳細](../packages/content/README.md#検査)）|
|`pnpm lint`、`pnpm typecheck`、`pnpm test`|全体の静的検査とユニットテスト|
|`pnpm e2e:studio`、`pnpm e2e:site`、`pnpm e2e`|ブラウザテスト|

`studio.cmd` は Node と pnpm を、同じフォルダの `.local`、git worktree の場合は本体側の `.local`、PC に導入済みのもの、の順に探す。

## 保護設定

- 両方の開発サーバーは、自分のアプリ・`packages`・`node_modules` 以外を配信しない。その中でも GLB・BLEND・動画・`.env`・`.local`・`test-results`・`assets/raw`・`assets/analysis` は拒否する。
- `pnpm check:dist` は、両アプリの出力に非公開の形式や端末固有のパスがないこと、サイトに Studio のコードと開発専用ページがないことを調べる。
- Studio の CSP は以前と同じ。サイトは Astro がビルド時に CSP を付け、開発サーバーには付かない。CSP の確認は `pnpm e2e:site`（ビルド後の出力を開く）で行う。

## 開発専用の接続確認ページ

`pnpm dev:site` の起動中だけ <http://127.0.0.1:4321/dev/avatar> を開ける。共通の読込・Avatar・Lighting・表情を、形のない合成 GLB（`@portfolio/avatar/testing/synthetic-glb`）で動かし、口の開きの数値を表示する。頭部は見えない。目視できる代替形状とモデルの受け渡しは #8 で扱う。

## 検証記録（2026-12-30、Windows）

### 移行前（896e12a）

lint、ユニットテスト 11 件、ビルド、合成 GLB の E2E 1 件、実モデルの E2E 2 件が成功。

### 移行後

|項目|条件|結果|
|---|---|---|
|クリーンな導入とビルド|新しいクローンで `install --frozen-lockfile` → Studio → サイトの順に個別ビルド|成功。出力は各アプリの `dist` に分かれ、`check:dist` で混入なし|
|静的検査・ユニットテスト|全パッケージ|lint・型検査・Vitest 11 件が成功|
|Studio の E2E（合成 GLB）|Playwright Chromium headless|1 件成功|
|Studio の E2E（実モデル、ローカルのみ）|B_mouth_jaw と B_brows_wide、同上（ソフトウェア描画）|7 件成功。手動選択、全表情、21 スライダー、照明、リセット、モデル交換時の解放を含む|
|サイトの E2E|ビルド後の出力と開発サーバー|3 件成功。React / Three.js の重複警告なし|
|Studio の出力|移行前のビルドと比較|JS は同一（ハッシュ一致）。CSS は README・docs の文章から拾われていた未使用クラスが減り 16,391 → 15,544 bytes|
|共通制御の変更|`presets.ts` の値を一時的に変更|両方の開発サーバーが新しい値を配信|
|配信除外|ダミーの GLB・BLEND・`.env`・`.local`・`assets/raw` を両サーバーに要求|内容の配信なし|
|`studio.cmd`|`.local` のない worktree から実行（ブラウザの自動起動は抑止）|本体側の Node / pnpm で起動|
|計測スクリプト|Edge、RTX 5060 Ti、60 Hz 表示|10 回の読込で geometry 8・texture 7、WebGL エラー 0。60 FPS は表示の上限で、[以前の 120 FPS](avatar-final.md) とは条件が違う|

実モデルの E2E は、内容を変えずに操作の区切りで 2 件から 7 件に分けた。互いに独立しているので並列に実行できる。

未確認：Mac、スマートフォン実機、Chromium 系以外のブラウザ、`studio.cmd` のダブルクリックによるブラウザの自動起動。
