# packages/content

人物・作品・出典を一元管理する場所です。Experience、Index（`/profile`）、詳細ページは同じデータから生成します。Markdown・JSON・JSON-LD（[#12](https://github.com/Fumiel/portfolio/issues/12)）もここから作ります。

- 担当しないこと：画面の見た目、頭部の制御、行動の選択。React・Three.js・Astro に依存しない。
- **現在の内容はすべて架空です。** 実名・連絡先・実案件の資料を、この公開リポジトリに入れないでください。

## 編集する場所

|ファイル|内容|
|---|---|
|`src/data/profile.ts`|人物、所属、連絡先、代表作の順番（`featured`）|
|`src/data/sample-*.ts`|作品1件につき1ファイル。追加したら `src/source.ts` に登録する|
|`src/schema.ts`|項目の型|
|`src/labels.ts`|状態や担当区分の表示名|

ID は言語によらず共通で、URL の一部になります（`/research/<id>/`、`/projects/<id>/`）。文章は `{ ja, en }` の形で同じ項目に並べます。英語は省略でき、`inLocale` は英訳がなければ日本語と `lang: "ja"` を返します。英語ページはまだありません。

## 値の状態

|書き方|意味|ページの表示|公開前検査|
|---|---|---|---|
|`confirmed(値)`|本人が確認し、公開してよい|そのまま|通る（仮の言い回しが残っていれば止まる）|
|`sample(値)`|仮データ|点線を付ける|止まる|
|`hidden()`|存在するが公開しない|「非公開」|通る|
|`missing`|未入力。「実績なし」という意味ではない|「未入力」|止まる|
|`none`|確認した結果、該当なし|「該当なし」|通る|

作品・所属・出典・リンクの `audience: "private"` は、存在も含めて出力から消します。`hidden("PRIVATE-TEST-…")` と `note` は除外を確かめるための架空の値です。`hidden` に実際の値を書いた場合と、`audience: "private"` の項目に `confirmed(値)` を書いた場合は、検査が止まります。

## 本人とチームの区別

`claims` は1件ごとに主体（`subject`：`self` / `team`）と段階（`stage`：`implemented` 実装、`conducted` 実施、`verified` 検証済み、`planned` 構想）を持ちます。本人の担当がない作品、チームなしの作品にあるチーム成果、出典のない「検証済み」は検査で止まります。公開する作品は、非公開の値を除いた後に残る内容で判定します。本人の担当がすべて `hidden` の作品や、非公開の出典しかない「検証済み」も止まります。

## 使い方

ページからは `@portfolio/content` を読み込みます。公開できる項目だけを写した `content`（Index・詳細・出力用）と `experience`（Experience 用）が得られます。項目を型に足しただけでは公開されず、`src/view.ts` への追加が必要です。`@portfolio/content/source` は除外前のデータなので、検査とテスト以外で使わないでください。

## 検査

|コマンド（ルートで実行）|内容|
|---|---|
|`pnpm test`|データの誤り、非公開値の除外、仮データの検出|
|`pnpm build`|データに誤りがあれば停止。出力に非公開のテスト値があれば失敗|
|`pnpm check:release`|仮データと未入力の一覧を出す。**現在は失敗するのが正常**|
|`pnpm build:release`|上の検査に通ったときだけサイトをビルドし、出力に仮データがないかも調べる|

`pnpm build` は仮データのままでも通ります。公開用の成果物は必ず `pnpm build:release` で作ってください（[#4](https://github.com/Fumiel/portfolio/issues/4)）。その際は `apps/site/src/pages/sample/` と `apps/site/public/sample/` も削除します。全ページの `noindex` は公開時に #4 で判断するため、自動では外れません。
