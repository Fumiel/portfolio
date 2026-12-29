# packages/behavior

人格・感情・自律行動の選択を置く場所です。実装は [Issue #2](https://github.com/Fumiel/portfolio/issues/2) で始めます。それまではコードも `package.json` も置きません。

- 担当すること：環境情報と時間から、次の行動・表情・視線の目標を決める。
- 担当しないこと：モデルの読込、モーフの制約、描画（`packages/avatar`）、画面・スクロール・遷移（`apps/site`）、原稿（`packages/content`）。
- 依存の向き：`behavior` は `@portfolio/avatar` の型と純粋関数（`control`・`presets`・`settings`）を利用できる。`avatar` から `behavior` は参照しない。
