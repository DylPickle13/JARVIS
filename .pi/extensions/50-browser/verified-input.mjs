// Fixed page action, serialized into the existing MCP code tool. No external state.
// Defaults stay unchanged (fixed 20 ms). `speed:'fast'` equals delayMs:0, which
// opts into bulk replacement; `speed:'human'` varies key holds and pauses.
// Never silently change append or slow-typing semantics.
// `focusTarget` (optional) is a Playwright locator resolved by the caller from
// ref/label/role/selector; without it, `body.selector` is focused as before.
export async function verifiedType(page, body, timeout, focusTarget) {
  const text = String(body.text);
  if (body.speed !== undefined && !['fast', 'human'].includes(body.speed)) throw new Error('Invalid typing speed (use fast or human); nothing was typed.');
  if (body.speed !== undefined && body.delayMs !== undefined) throw new Error('Pass either speed or delayMs, not both; nothing was typed.');
  const delay = body.speed === 'fast' ? 0 : body.delayMs === undefined ? 20 : Number(body.delayMs);
  if (!Number.isFinite(delay) || delay < 0 || delay > 1000) throw new Error('Invalid typing delay');
  // Leave headroom for extension round trips. Reject BEFORE focus/clear/input.
  if ((text.length > 1000 && !(delay === 0 && body.clear)) || text.length * delay > 30000) {
    throw new Error('Long slow typing exceeds the safe action budget. Use speed:"fast" (or delayMs:0) and clear:true for verified bulk replacement; no field was changed.');
  }
  const target = focusTarget || (body.selector ? page.locator(body.selector) : null);
  if (target) {
    // Focusing changes no field value: a missing/hidden target is a known no-op.
    await target.focus({timeout}).catch(error => {
      const message = String(error?.message || error);
      if (/strict mode violation/.test(message)) throw new Error(`${message.split('\n')[0]}\nTyping target matched several elements; nothing was typed. Pass nth (0-based) or a more specific target.`);
      if (/Timeout|not found|does not match/i.test(message)) throw new Error(`Typing target was not found/focusable within ${timeout}ms; nothing was typed.`);
      throw error;
    });
  }
  const handle = await page.evaluateHandle(() => {
    let e = document.activeElement;
    while (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement;
    return e;
  });
  try {
    const element = handle.asElement();
    if (!element) throw new Error('No editable element focused; nothing was typed. Pass selector, ref, label or x/y of the field.');
    const before = await element.evaluate(e => {
      const plain = e.tagName === 'TEXTAREA' || (e.tagName === 'INPUT' && ['text','search','email','url','tel','password'].includes(e.type));
      const supported = e.tagName === 'TEXTAREA' || (e.tagName === 'INPUT' && !['button','submit','checkbox','radio','file','hidden','reset','image','range','color'].includes(e.type)) || e.isContentEditable;
      let start = null, end = null;
      // email/number inputs throw or return null instead of exposing a caret.
      try { start = e.selectionStart; end = e.selectionEnd; } catch {}
      return {plain, editable: !e.disabled && !e.readOnly && supported,
        value: e.isContentEditable ? e.textContent : e.value,
        start, end, tag: e.tagName};
    });
    if (!before.editable) throw new Error('No supported editable element focused; nothing was typed. Pass selector, ref, label or x/y of an input/textarea.');
    if (text.length > 1000 && !before.plain) throw new Error('Long bulk replacement requires a plain text input or textarea; no text was changed.');
    const normalized = before.tag === 'TEXTAREA' ? text.replace(/\r\n?/g, '\n') : text;
    let expected;
    if (body.clear) expected = normalized;
    else if (Number.isInteger(before.start) && Number.isInteger(before.end)) {
      expected = before.value.slice(0, before.start) + normalized + before.value.slice(before.end);
    } else if (before.value === '') {
      // Any insertion point in an empty field yields exactly the typed text.
      expected = normalized;
    } else {
      throw new Error('Cannot verify this field insertion range. Use clear:true for a verified replacement; no text was changed.');
    }
    const isFocused = () => element.evaluate(e => {
      let focused = document.activeElement;
      while (focused?.shadowRoot?.activeElement) focused = focused.shadowRoot.activeElement;
      return e.isConnected && focused === e;
    });
    const assertFocused = async () => {
      if (!await isFocused()) throw new Error('JARVIS_INPUT_UNCERTAIN: target focus changed; inspect before retrying');
    };
    await assertFocused();
    let method = 'keyboard';
    if (body.clear && delay === 0 && before.plain) {
      // One bounded Playwright operation, rather than thousands of CDP key events.
      await element.fill(text, {timeout});
      method = 'fill';
    } else {
      if (body.clear) await element.fill('', {timeout});
      await assertFocused();
      if (body.speed === 'human') {
        // Uneven key holds and gaps, longer after words and longest after
        // punctuation. Planned up front and compressed to fit the 30 s budget.
        const random = (min, max) => min + Math.random() * (max - min);
        const chars = Array.from(normalized);
        const keys = chars.map((char, i) => ({char, hold: random(20, 50), gap: random(20, 70)
          + (!/\s/.test(char) ? 0 : /[.,!?;:]/.test(chars[i - 1] || '') ? random(120, 320) : random(30, 110))}));
        const scale = Math.min(1, 30000 / keys.reduce((sum, key) => sum + key.hold + key.gap, 0));
        for (const [i, {char, hold, gap}] of keys.entries()) {
          await page.keyboard.type(char, {delay: Math.floor(hold * scale)});
          // Node-side timer: the snippet VM has no setTimeout.
          if (i < keys.length - 1) await page.waitForTimeout(Math.floor(gap * scale));
        }
      } else await page.keyboard.type(text, {delay});
    }
    // The value is the receipt. Segmented fields (e.g. Workday dates) move focus
    // to the next segment once complete; if keystrokes had gone elsewhere, the
    // target would be missing them and fail this comparison instead.
    const after = await element.evaluate(e => ({connected: e.isConnected, value: e.isContentEditable ? e.textContent : e.value}));
    const focusMoved = !await isFocused();
    if (!after.connected) throw new Error('JARVIS_INPUT_UNCERTAIN: target was replaced while typing; inspect before retrying');
    if (after.value === expected) return {typedCharacters:text.length, valueVerified:true, inputMethod:method, ...(focusMoved ? {focusMoved:true} : {})};
    // Masked inputs reformat digits, e.g. 2898923769 -> (289) 892-3769 or 90000 -> 90,000.
    const formatting = /[\s()+\-./,$]/g;
    const digits = String(expected).replace(formatting, '');
    if (/^\d{3,}$/.test(digits) && /^[\d\s()+\-./,$]*$/.test(String(after.value)) && String(after.value).replace(formatting, '') === digits) {
      return {typedCharacters:text.length, valueVerified:true, valueFormatted:true, inputMethod:method, ...(focusMoved ? {focusMoved:true} : {})};
    }
    throw new Error('JARVIS_INPUT_UNCERTAIN: field value did not match requested text; inspect before retrying');
  } finally {
    await handle.dispose();
  }
}
