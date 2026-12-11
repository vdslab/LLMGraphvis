# 0063. Gemini の単価は Vertex の料金表を正とし、既定モデルを Gemini 4 Hydrogen にする

- **状態**: 採用
- **日付**: 2026-12-11

## 背景

- **単価表が Vertex の請求とずれていた。** `pricing.py` は AI Studio の有料枠の
  単価を載せ、「Vertex 経由でも同じ単価」と仮定していた。2026-12-11 に Cloud
  Billing Catalog API で Vertex AI の SKU を取得したところ、`gemini-3.8-flash` の
  通常（Online）単価は入力 $1.50・キャッシュ $0.15・出力 $7.50 だった。単価表は
  2026 年中を $0.75 / $0.075 / $3.75 としており、コストを半分に見積もっていた。
  Gemini 4 系と Flash-Lite 系の通常単価は単価表と一致した。
- **単価の確認が手作業だった。** 料金ページを人が読んで書き写しており、ずれに
  気づく仕組みがなかった。
- **既定モデルの扱い。** ADR [0007](./0007-gemini-3-model-contract.md) と
  [0043](./0043-model-generations-and-pricing.md) は「最新の安定版 Flash」を既定に
  してきた。Gemini 4 世代には Flash の名前を持つモデルがない。Google は
  `gemini-3.6-flash` と `gemini-3.7-flash` の後継に `gemini-4-hydrogen` を指定して
  おり、Vertex での単価は `gemini-3.8-flash` と同じになった。

## 決定

1. **Gemini の単価は Vertex（Gemini Enterprise Agent Platform）の global
   エンドポイントの通常単価を正とする。** このアプリは Vertex 経由で Gemini を
   呼ぶため。`gemini-3.8-flash` は 2026-12-10 から $1.50 / $0.15 / $7.50 とする。
   この日付は Billing Catalog が返した単価の適用開始時刻である。
2. **Gemini の既定モデルを `gemini-4-hydrogen` にする。** 同じ単価で新しい世代の
   モデルを使える。`gemini-3.8-flash` は選択肢に残す。
3. **単価の確認にスクリプトを使う。** `backend/app/services/llm/pricing_check.py` が Billing
   Catalog API から Vertex AI の SKU を取得し、単価表との差を一覧にする。
   単価表は自動では書き換えない。差を人が確かめてから直し、コミットする。

## 根拠

- 実行時に料金を取得して単価表を差し替える案は採らない。Billing Catalog が返す
  のは現在の単価だけで、予告された値上げを表せない。取得の失敗や SKU 名の変化で、
  記録されるコストが気づかないうちに変わる。研究の数値として、いつどの単価を
  使ったかを git の履歴に残したい。記録済みのコストは呼び出し時に計算して保存して
  いる（`llm/usage.py`）ので、単価表を直しても過去の記録は変わらない。
- Off-Peak の単価（通常の半額）は、どの条件で適用されるかを確認できていない。
  通常単価を使い、見積もりが高めに出る側に倒す。
- Anthropic と OpenAI には料金を返す公式の API が見当たらないため、従来どおり
  料金ページを人が確認する。
- `gemini-4-hydrogen` は Google の「短期提供」枠にあり、後継が出ると廃止日が
  決まる（予告は 45 日以上前）。廃止時は ADR
  [0050](./0050-gemini-4-lineup-and-retired-models.md) の
  `RETIRED_GEMINI_MODELS` で後継に置き換えられるので、既定にしても会話は壊れない。

## 帰結

- `backend/app/services/llm/pricing.py`: Gemini の単価の出典は Vertex の料金表。
- `backend/app/services/llm/providers/defaults.py`: `DEFAULT_GEMINI_MODEL` は
  `gemini-4-hydrogen`。ADR 0007 と 0043 の「既定は最新の安定版 Flash」を置き換える。
- `backend/app/services/llm/pricing_check.py`: Gemini のモデルを追加したり単価を見直したり
  するときに実行する。
