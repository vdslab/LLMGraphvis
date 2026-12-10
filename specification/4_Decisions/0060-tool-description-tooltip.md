# 0060. チャットのツール名にホバーすると、そのツールの説明の要約を出す

- **状態**: 採用
- **日付**: 2026-12-10
- **関連**: [0027](./0027-skills-are-the-only-procedures.md)（ツールとスキルの対応）、[0057](./0057-conversation-rail.md)（ホバーで中身を見せる）

## 背景

応答の中のツール呼び出しには `analysis_detect_communities` のようなツール名しか出ない。
名前から中身を推測できない利用者は、エージェントが何をしたのかを確かめられない。
ツールの説明は docstring と `Field(description=...)` にあり、モデルにはそのまま渡っているが、
利用者の目には触れない。

## 決定

1. **backend が `GET /api/v1/chat/tools` で `[{name, summary}]` を返す**。対象はエージェントが
   使える全ツールで、MCP ツール（`mcp_client.get_tools()` のキャッシュ）とローカルツールを含む。
2. **summary は description の先頭の段落**（最初の空行まで）とし、改行を詰め、長すぎれば
   切り詰める。引数の説明や使い分けの注意は出さない。
3. **フロントは一度だけ取得してメモリに持ち**、`ToolCall` のツール名にホバーまたは
   フォーカスすると summary をツールチップで出す。取得できなければ今まで通り名前だけを出す。
4. **説明文は表示のために書き換えない**。docstring はモデル向けのプロンプト面であり、
   表示はその先頭段落を借りるだけにする。

## 根拠

- **`common/mcp_tools.json` をビルド時に取り込む案**は却下した。マニフェストは引数名しか
  持たず、ローカルツールも含まない。説明を足すとマニフェストの役割（ADR 0027 の検査）が変わる。
- **SSE の `tool_execution` イベントに説明を載せる案**は却下した。保存済みの会話を開き直すと
  イベントは届かないので、過去のツール呼び出しには説明が出ない。
- **description 全文を出す案**は却下した。モデル向けの長い注意書きが多く、ツールチップに
  収まらない。先頭段落は docstring の慣習で要約になっている。

## 帰結

- docstring の先頭段落が、そのまま利用者向けの要約として見える。先頭段落を書き換えるときは
  人が読んでも意味が通るかを気にする必要がある。
- MCP サーバーに届かないときも API は失敗せず、ローカルツールだけを返す。
- 実装: `backend/app/services/llm/tool_summaries.py`、`backend/app/api/v1/endpoints/chat.py`、
  `frontend/src/hooks/useToolDescriptions.js`、`frontend/src/components/chat/ToolCall.jsx`。
