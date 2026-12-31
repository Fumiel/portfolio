# Avatar Studio | Issue #1

[Windows の起動手順](../README.md) · [眉の可動域](head-brows-range.md) · [視線補正](head-eyes-calibration.md) · [まばたき](head-blink.md)

**現行版は [B_mouth_jaw の仕様・検証結果](avatar-final.md) を参照してください。** 以下のモデル数値と性能は旧版 B_brows_wide の記録です。Studio の画面は `apps/studio`、図の avatar/ は `packages/avatar/src` にあります（[構成と対応表](workspace.md)）。

## 構成と採用理由

- [React](https://react.dev/versions) 19.3.1 と [TypeScript](https://www.typescriptlang.org/tsconfig/strict.html) 6.0.3 strict で設定とコンポーネント間の契約を型検査。[Vite](https://vite.dev/guide/) 8.4.4 でローカル起動と静的ビルドを行う。
- [R3F](https://r3f.docs.pmnd.rs/getting-started/installation) 9.8.2 で React と描画ループを連携。[Three.js](https://threejs.org/manual/en/installation.html) 0.187.0 の GLTFLoader と WebGL 2、[Drei](https://drei.docs.pmnd.rs/getting-started/introduction) 10.7.9 の Environment と Lightformer を使用。R3F の peer は React/DOM >=19 <19.4、Three >=0.156。Drei の peer は React/DOM ^19、R3F ^9、Three >=0.159。導入版はすべて範囲内。
- [Zustand](https://zustand.docs.pmnd.rs/getting-started/introduction) 5 で目標値を共有。[Tailwind CSS](https://tailwindcss.com/docs/installation/using-vite) 4 の Vite プラグインと [shadcn/ui](https://ui.shadcn.com/docs/installation/vite) の Button を利用。Button は公式レジストリのソースを個別の Radix Slot とローカル配色に合わせた。
- [ESLint](https://eslint.org/docs/latest/use/getting-started) 10 と typescript-eslint 8.76 で静的検査。後者の TypeScript 上限が 6.1 未満のため 6.0 系を選択。[Vitest](https://vitest.dev/guide/) 5 で純粋関数、[Playwright](https://playwright.dev/docs/intro) 1.66 で DOM と実描画を検査。正確な依存解決は pnpm-lock.yaml に固定。

```mermaid
flowchart TD
  App[main.tsx / ファイル選択] --> Loader[avatar/model.ts]
  App --> Panel[Panel / 表情・動き・照明]
  Panel --> Store[store.ts / Zustand]
  Panel --> Presets[avatar/presets.ts]
  Presets --> Logic[avatar/control.ts]
  Loader --> Preview[Preview / Canvas・カメラ]
  Preview --> Meter[Meter / 約0.75秒ごとの集計]
  Preview --> Lighting[avatar/Lighting]
  Preview --> Avatar[avatar/Avatar / useFrame]
  Store --> Lighting
  Store --> Avatar
  Avatar --> Logic
```

## モデルと制御

採用 GLB は 1,349,412 bytes。head_root の直下は eye_L、eye_R、head。頭部の2プリミティブは読み込み後に別々の Mesh になる。頂点数は glTF POSITION の合計で、UV 境界・法線分割などの重複を含む。

|部位|頂点|三角形|初期粗さ|
|---|---:|---:|---:|
|eye_L / eye_R 各眼|217|360|0.25|
|skin|6,189|2,063|0.60|
|hair|8,701|2,901|0.40|
|合計|15,324|5,684| |

Metallic は全て0。肌と髪は埋め込み JPEG 1枚（2048×2048）を共有。眼球に画像なし。頂点法線と色を維持し、半球光、方向光、後方の縁取り光、3枚の発光面から生成した反射を使う。外部 HDRI は不要。環境生成をメモ化し、強度は scene で変更する。

- Blender の (X,Y,Z) を glTF では (X,Z,−Y) として扱う。制作スクリプトの正面 −Y、上 +Z はブラウザでは正面 +Z、上 +Y。眼球中心は左 (0.246, −0.054, 0.446)、右 (−0.204, −0.083, 0.435)。正面から見て画面右がキャラクターの左。補正 10.1° / 10.4° は焼き込み済み。初期回転はゼロ。
- 頭部と眼球は YXZ 順。左右は Y 軸、上向きは負の X 回転。初版は頭部の左右65°・上下35°を上限とした。現行版は側面・背面確認用に左右180°へ拡張した。視線はポインター位置を正規化し、カメラ注視時には頭部ローカル空間で左右それぞれの眼球中心からカメラまでの方向を使う。手動角度を加え、ゲインを掛けて左右30°・上下18°に制限。0.85 はゲインを初期値から左へ3段階。正面ボタンで追従を解除できる。
- 左右ごとの blink、lidUp、lidDown、browRaise、browLower、browInnerUp、browOuterUp に Left / Right を付けた14個。名前で各 Mesh の辞書を引く。まぶたは「上げ − 下げ ＋ 追従時の眼球仰角 / 18」を ±1 に制限し、同じ側の (1 − blink) を掛けて上下に振り分ける。閉眼値は手動値と瞬き波形の大きい方。初期周期は初回3秒、以後2.7〜4.7秒で、閉じ始めから開き終わりまで260 ms。
- 眉下げは眉全体上げ・眉頭上げと相殺する。上向き3キーは同じ側の合計が1以下になるよう比率を保って縮小。眉下げ中の眉尻上げは検証済みの怒りに合わせて最大0.6。プリセットと手動設定、および毎フレームの補間後に制約を適用する。スライダーは目標値を示す。驚きは両眉を1まで上げ、任意で両 lidUp を0.45追加する。
- 設定値はストア、時刻と補間中の値は ref と Three.js オブジェクトが保持する。ファイルはブラウザ内で解析し、ローダーの URL を blob / data に制限。モデル交換後に旧ジオメトリ・マテリアル・テクスチャと ImageBitmap を解放する。

## 本番への移植

サイトからは `@portfolio/avatar/Avatar`・`Lighting`・`model` などを読み込み、Canvas 内に Avatar と Lighting を置く。サイトの表示部品は `apps/site/src/head/HeadStage.tsx`、読込と解放は[頭部モデルの読込](model-loading.md)を参照。モデルと安定した getSettings 関数、正規化した pointer を渡す。既定値は settings.ts、表情は presets.ts の expression を使用。Studio のカメラ配置と破棄は Preview の Scene にある。モデル交換時は Avatar の key も更新する。検証パネル、計測、開発時の ?inspect、Zustand ストアは `apps/studio` に残し、サイトには持ち込まない。配信用アセットの権利と公開範囲は別途確認する。

現行版では指定の階層と14キーを必須とし、口・顎の7キーは名前で個別に検出する。

## 2026-12-21 検証記録

Windows、Vite 開発サーバー、Playwright Chromium 161.0.8219.4 headless、DPR 1、録画あり。WebGL のレンダラーは ANGLE Vulkan SwiftShader。物理 GPU のハードウェアアクセラレーションは使われていない。モバイルは同じブラウザの表示サイズを変更し、同じ読み込み済みモデルを使用した。実際のスマートフォンは未検証。

|表示領域|FPS|平均フレーム間隔|ドローコール|
|---|---:|---:|---:|
|1360 × 850|34.9|28.6 ms|4|
|390 × 844|60.0|16.7 ms|4|

最終実行の正面表示時に、約0.75秒間の平均を各1回記録した。GPU 単体の処理時間や長期平均とは異なる。Load は File の読み出しから解析・境界計算まで42.4 ms。シェーダーの初回コンパイルや初回表示までの時間は含まない。

- ESLint、strict 型検査、Vite ビルド、Vitest 7件、Playwright 2件が成功。非公開ファイルを指定しない実行でも合成 GLB の1件が成功し、実モデルの1件はスキップされた。
- 肌と髪に各14個の位置・法線モーフを確認。疎なアクセサは計56。左右閉眼時に肌の面積ゼロの56面すべてが面積を持つことを getVertexPosition で確認した。眉スライダーで両 Mesh の同名キーの実値が同期した。
- 7表情、驚きの2方式、瞬き・左右ウインク、視線と頭部の追従、カメラ注視、独立視線、照明・光沢、回転中の複合表情、リセットと再読み込みを操作。再選択時の旧ジオメトリの dispose を検出。最終実行のコンソールエラーと WebGL エラーは0。外部 HTTP 通信・アップロードなし。GLB と BLEND の作業前後のハッシュは一致した。
- 画像レビューで顎がズーム操作部に重なる問題を見つけ、画面高に応じてカメラ距離を調整。設定変更時の環境再生成を抑え、モデル交換時の重複キーとリソース解放の順序を修正した。スクリーンショット19枚と操作動画は非公開の .local/review に保存。

### 残課題

物理 GPU・モバイル実機・他ブラウザでの比較、長時間のメモリ推移、極端なモーフ組み合わせでの面反転の網羅検査は未実施。許容済みの閉眼時の暗線と生え際による可動域の左右差は残っている。Three.Clock の非推奨警告とキャプチャ時の ReadPixels 性能警告を観測した。ビルドの JS は約1.30 MB（gzip 約363 KB）でサイズ警告が出る。本番への移植時には3D表示の遅延読み込みを検討する。
