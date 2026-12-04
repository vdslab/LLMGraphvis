# 0051. REST の入口は呼び出し元のあるものだけ残し、エラーの規約はツール側に置く

- **状態**: 採用
- **日付**: 2026-12-04

## 背景

networkx-api には MCP ツールと REST の 2 つの入口がある。仕様（1_Backend.md 1.2.3、
3_NetworkXAPI.md 3.6）は「片方の入口にしか存在しない機能を作らない」と定めていた。
実際には守られておらず、守る理由もなくなっていた。

- 会話の中の操作はすべて MCP ツールで呼ぶ。REST を呼ぶのは backend のアップロードと
  export、描画データの取得（ADR 0035, 0045）、評価スクリプトのスナップショット取得だけである。
- サブグラフ（ego、from-nodes、path、k-core、最大連結成分、ノードを含む成分、一覧、filter）、
  `/initialize`、`/centrality`、`nodes/search`、`nodes/{node_id}`、`nodes/top`、`PUT /metadata`、
  `POST /layout`、`POST /visualization` には、テスト以外の呼び出し元がなかった。
- 呼ばれない入口も、引数やスキーマの変更に追従させる必要がある。`POST /visualization` は
  描画データを `build_visualization` とは別の方法で組み立てていた。

1_Backend.md 1.6 は、REST のエラー本文に `error_code`・`message`・`context` の 3 つを
必ず揃えると定めていた。根拠は「エラー本文がモデルに読まれるから」である。
しかし、モデルが読むのはツールのエラーであり、REST のエラーではない。REST の `detail` は
文字列で、読むのは画面とログだけである。この規約を守っている実装はひとつもなかった。

## 決定

- networkx-api の REST の入口は、呼び出し元があるものだけ残す。残すのは `import`、`export`、
  `layout/initial`、`GET visualization`、`GET metadata`、`attributes/nodes`、`attributes/edges` である。
- 「両方の入口に同じ機能を用意する」という規則はやめる。新しい機能は MCP ツールとして作る。
  REST の入口は、backend か評価スクリプトが呼ぶ必要ができたときに足す。
- ロジックを `app/logic/` に置き、入口を薄く保つ規則は残す。
- エラーの規約は、モデルが読む **ツールのエラー** について定める。エラーの文面には、
  何が悪かったか、実際に渡された値、どうすれば直るかを書く。JSON の形は求めない。
  REST のエラーは `detail` に文字列を入れるだけでよい。

## 根拠

- 入口を両方に揃える規則は、ロジックが重複するのを防ぐためのものだった。ロジックを
  `app/logic/` にまとめる規則だけでも、その目的は果たせる。呼ばれない入口を揃え続けるのは、
  保守のコストがかかるだけである。
- 呼ばれない入口を「デバッグ用」として残す案は退けた。デバッグは MCP ツールを直接呼べばできる。
  残しておくと、ツールと違う結果を返す入口が残る（`POST /visualization` がそうだった）。
- REST のエラーに 3 項目を揃える案も退けた。モデルが読まない経路に、モデル向けの形を
  強いることになる。モデルの自己修正に効くのは、ツールのエラーの文面である。

## 帰結

- 削除：`app/api/v1/endpoints/analysis.py`、`subgraphs.py`、`networks.py` と `layout.py`、
  `visualization.py` の該当ルート、そのルートだけが使っていたスキーマと `search.search_nodes`。
- 呼び出し元のない REST の入口は、これからも足さない。足すときは、呼び出し元を同時に作る。
- ツールのエラーは `handle_tool_errors` が文字列にする。文面の質は、例外を投げる
  ロジック側の責任である。
- 描画データを組み立てる経路は `visualization_builder` だけになる。`visualizer.generate_visualization_data`
  は REST からは呼ばれなくなり、テストだけが使う。
