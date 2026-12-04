# 0053. サブグラフを作るツールと表示するツールを分ける

- **状態**: 採用
- **日付**: 2026-12-04

## 背景

サブグラフを作るツールには、意味の違う 2 種類があった。

- `subgraph_create_*`、`subgraph_ego_network`、`subgraph_k_core`、`subgraph_community`、
  `subgraph_largest_component`、`subgraph_high_degree_nodes` は、作ると同時に表示を切り替えて
  描画した（`new_network_id` を返し、フック `on_new_network_id` が切り替える）。
- `subgraph_extract_*` と `subgraph_edge_backbone` は ID を返すだけで、表示は変えなかった
  （ADR 0040）。座標も引き継がないので、表示するにはレイアウトの計算が別に必要だった。

表示を切り替える経路も 4 つあった。`visualization_switch_network`、`network_select`
（分析の対象だけ変え、描画しない）、ローカルツールの `switch_to_main_network` と
`switch_to_parent_network` である。そのため「分析の対象」と「表示しているネットワーク」が
ずれることがあり、どちらを使うかをモデルが迷っていた。

利用者からは、次の操作を扱いたいという要望があった。

- サブグラフを作るだけで、表示は変えない
- サブグラフだけを表示する
- 親のネットワークの上で、サブグラフに含まれるノードだけ色を変える

また、ノードを一覧するツールが 2 つあった。`node_filter` は条件に合うノードを順不同で返し、
`node_get_top_ranked` は数値の属性 1 つで上位を返す。「コミュニティ 3 の中で次数の高い順に
10 件」のような質問には、どちらも 1 回では答えられなかった。

## 決定

- **作る**：`subgraph_extract_nodes`、`subgraph_extract_filter`、`subgraph_extract_ego`、
  `subgraph_edge_backbone` の 4 つにする。どれも `created_network_id` を返すだけで、表示は
  変えない。k-core、最大連結成分、上位 N 件は `subgraph_extract_filter` で保存済みの属性から
  切り出す（ADR 0052）。
- **座標を引き継ぐ**：作ったサブグラフは、親の座標とスタイルを引き継ぐ。表示すると、親の中で
  同じ位置にあったとおりに見える。並べ直すときは `layout_*` を呼ぶ。
- **表示する**：`visualization_switch_network(network_id)` だけにする。分析の対象は、
  いつも表示しているネットワークとする。
- **親と main の ID はコンテキストで伝える**：毎ターンの `[Current Network Context]` に、
  親のネットワークと main（元の全体）のネットワークの ID を書く。
- **サブグラフだけ色を変える**：`visualization_highlight` に `subgraph_id` を足す。親の画面で、
  サブグラフに含まれるノードを強調する。サブグラフを表示したうえで色を変えるときは、普通の
  スタイルのツールを使う。
- **ノードの一覧は `node_filter` に寄せる**：`node_filter` が `subgraph_extract_filter` と同じ
  `conditions`・`rank_by` を受け取り、値付きの一覧を返す。
- **引退させるツール**は非推奨として残し、`DEPRECATED_TOOL_NAMES` に入れてツールの検索に
  出さない。古い会話を再生するためである。対象は次の 11 個である。
  - 作って表示まで切り替える 7 つ（`subgraph_create_from_nodes`、`subgraph_create_by_filter`、
    `subgraph_ego_network`、`subgraph_community`、`subgraph_k_core`、`subgraph_largest_component`、
    `subgraph_high_degree_nodes`）
  - `network_select`、`switch_to_main_network`、`switch_to_parent_network`
  - `node_get_top_ranked`

  ローカルツールの 2 つは、モデルに見せるツールの一覧からも外す。フック `on_new_network_id`
  は古いツールのために残すが、新しいツールは使わない。

## 根拠

- 作ると同時に表示するツールを残す案は退けた。「作るだけ」と「表示する」を組み合わせれば
  同じことができ、2 種類の意味が混ざっていることが迷いの原因だった。
- 作ったときに座標を引き継がない案（ADR 0040 までの形）も退けた。表示するたびにレイアウトの
  計算が要り、親のどこを切り出したのかが見えなくなる。
- 分析の対象と表示を別々に持てる `network_select` を残す案も退けた。画面に見えていない
  ネットワークを分析していると、利用者にもモデルにも結果の意味が分からなくなる。
- 親を辿るローカルツールを残す案も退けた。親と main の ID がコンテキストにあれば、
  `visualization_switch_network` 1 つで足りる。
- `node_get_top_ranked` に条件を足す案は退けた。`subgraph_extract_filter` と同じ選び方の
  言葉にそろえれば、「一覧で確かめる → 同じ引数で切り出す」がそのまま通る。

## 帰結

- 新しく作るツールは `new_network_id` を返さない。表示を切り替えるのは
  `visualization_switch_network` だけである。
- backend の `GET /networks/{id}/nodes/top` は、内部で `node_filter` を呼ぶ。
- `subgraph_suggest_reduction` の最大連結成分・k-core・次数の候補は、属性を保存する分析
  （`first`）と `subgraph_extract_filter` の 2 回の呼び出しで適用する。k-core の候補を
  `analysis_core_number` で適用できるよう、このツールは自己ループを拒否せず無視する
  （無視した数を `self_loops_ignored` で返す）。
- 表示していないネットワークへの `analysis_*`・`layout_*`・`visualization_*` は、
  ガード `guard_scope_is_shown_network` が拒否する。
- 実装：`networkx-api/app/mcp/tools/subgraph/atomic.py`、`logic/extraction.py`、
  `mcp/tools/visualization/view.py`、`mcp/tools/node/operations.py`、`logic/network_metadata.py`、
  backend の `llm/context.py`、`llm/tool_catalog.py`、`llm/local_tools/`、スキル、`prompts.py`。
