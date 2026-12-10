import { looksJapanese } from '../../utils/chatInteraction';

/** Chrome only: parameter and tool names are shown verbatim; each row's description is
 * written by the agent in the conversation language, the tool's own one kept as a tooltip. */
const STRINGS = {
  en: {
    apply: 'Apply',
    applying: 'Applying…',
    suggest: 'Set suggested',
    reset: 'Reset to initial',
    confirm: 'Use these values',
    extract: 'Extract and show',
    extractHint: 'Make a network of just what the filter shows, and switch to it.',
    extractRequest: 'Extract what this filter shows as a new network and show it.',
    confirmHint: 'Apply your changes before confirming.',
    unapplied: 'not applied',
    current: 'current',
    suggested: 'suggested',
    range: 'range',
    step: 'step',
    history: (n) => `Changes (${n})`,
    agent: 'agent',
    form: 'panel',
    lastRun: 'Last run',
    hint: 'You can also adjust this in words in the chat, e.g. “a bit finer”.',
    confirmed: 'Confirmed',
    superseded: 'Replaced by a newer panel',
    expired: 'Not available for the current view',
    valueOf: (name) => `${name} value`,
  },
  ja: {
    apply: '適用',
    applying: '適用中…',
    suggest: '推奨値にセット',
    reset: '初期値に戻す',
    confirm: 'この値で決定',
    extract: 'この条件で抽出して表示',
    extractHint: 'フィルターで見えている部分だけのネットワークを作り、表示を切り替えます。',
    extractRequest: 'このフィルターで見えている部分を新しいネットワークとして抽出して表示して。',
    confirmHint: '変更を適用してから決定してください。',
    unapplied: '未適用',
    current: '現在',
    suggested: '推奨',
    range: '範囲',
    step: 'step',
    history: (n) => `変更履歴（${n}）`,
    agent: 'エージェント',
    form: 'パネル',
    lastRun: '直近の実行',
    hint: 'チャットで「もう少し細かく」のように言葉でも調整できます。',
    confirmed: '決定済み',
    superseded: '新しいパネルに置き換えられました',
    expired: '現在の表示では利用できません',
    valueOf: (name) => `${name} の値`,
  },
};

/** Match the chrome to the language the agent wrote the panel in. */
export const tuningStringsFor = (tuning) => (
  looksJapanese([
    tuning.question,
    ...(tuning.fields ?? []).flatMap((f) => [f.label, f.rationale, f.low_label, f.high_label]),
  ].filter(Boolean).join(' ')) ? STRINGS.ja : STRINGS.en
);
