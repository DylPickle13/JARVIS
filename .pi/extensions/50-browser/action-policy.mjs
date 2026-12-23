// Deadlines bound the client's wait, NOT execution cancellation. The recovery
// quarantine was removed at the owner's request (2026-10-15); a deadline now
// resets the connection like any other transport failure.
export function actionDeadlineMs(path, body = {}) {
  if (path === '/scroll') return 15000;
  if (path === '/type' && body.clear && (body.delayMs === 0 || body.speed === 'fast')) return 30000;
  return 150000;
}

export function isRequestDeadline(error) {
  return error?.code === -32001 || error?.outcomeUnknown === true || /(?:MCP error -32001|Request timed out)/i.test(String(error?.message || error));
}

// Our own fixed actions say so explicitly when they failed BEFORE touching the
// page (e.g. a click target that never became actionable). Such an outcome is
// known, so it must not fence the session like an uncertain mutation.
export function isNoOpFailure(message) {
  return /nothing was clicked|no (?:field|text) was changed|nothing was typed|No action performed/i.test(String(message));
}

export function isLocalActionFailure(path, message) {
  return ['/type','/click','/key','/scroll','/upload','/open'].includes(path) &&
    /TimeoutError|JARVIS_INPUT_UNCERTAIN/.test(message) && !isNoOpFailure(message);
}

export function failureKind(error) {
  if (isRequestDeadline(error)) return 'unacknowledged-deadline';
  if (/JARVIS_INPUT_UNCERTAIN/.test(String(error?.message || error))) return 'input-verification';
  if (isNoOpFailure(error?.message || error)) return 'no-op-failure';
  if (/TimeoutError/.test(String(error?.message || error))) return 'action-timeout';
  return 'action-or-preflight-error';
}

// Playwright key names are case-sensitive ("ENTER" is an unknown key). Fix the
// case of named keys/modifiers only; single characters keep their case, since
// "C" and "c" type different text.
const NAMED_KEYS = ['Enter','Tab','Escape','Backspace','Delete','Insert','Home','End','PageUp','PageDown',
  'ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Space','Control','Shift','Alt','Meta','ControlOrMeta','CapsLock',
  'F1','F2','F3','F4','F5','F6','F7','F8','F9','F10','F11','F12'];
const KEY_ALIASES = {esc:'Escape',return:'Enter',del:'Delete',up:'ArrowUp',down:'ArrowDown',left:'ArrowLeft',right:'ArrowRight',
  ctrl:'Control',cmd:'Meta',command:'Meta',option:'Alt',opt:'Alt',pgup:'PageUp',pgdn:'PageDown',pagedn:'PageDown',spacebar:'Space'};
const KEY_LOOKUP = new Map([...NAMED_KEYS.map(k => [k.toLowerCase(), k]), ...Object.entries(KEY_ALIASES)]);

export function normalizeKey(key) {
  const text = String(key ?? '');
  // "+" alone, or a trailing "++" (e.g. Control++), is the plus key itself.
  const plusKey = text.endsWith('++');
  const body = plusKey ? text.slice(0, -2) : text;
  const parts = text.length > 1 && body ? body.split('+') : [text];
  const normalized = parts.map(part => (part.length > 1 ? KEY_LOOKUP.get(part.toLowerCase()) ?? part : part)).join('+');
  return plusKey && body ? normalized + '++' : normalized;
}
