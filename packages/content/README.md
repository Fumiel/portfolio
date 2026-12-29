# packages/content

人物・作品・出典・言語別原稿と、そこから各ページや AI 向け出力を生成するための共通データを置く場所です。データ設計は [Issue #11](https://github.com/Fumiel/portfolio/issues/11) で始めます。それまではコードも `package.json` も置きません。

- 担当すること：Experience・Index・詳細ページ・Markdown・JSON・JSON-LD が共有する唯一の情報源。
- 担当しないこと：画面の見た目、頭部の制御、行動の選択。React・Three.js に依存させない。
- 開発中はすべて仮データを使う。実名・連絡先・実案件の資料をこの公開リポジトリに入れない。
