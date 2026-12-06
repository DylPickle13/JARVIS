const PLAIN_WORD = /^[A-Za-z0-9_/@%+=:,./-]+$/;

/** Quote one argument for a POSIX shell (sh, bash, zsh). The result is always exactly one word. */
export function shellQuote(value: string): string {
  return `'${value.replace(/'/g, `'\\''`)}'`;
}

/** As shellQuote, but plain words stay bare. For showing a command to a person. */
export function shellQuoteIfNeeded(value: string): string {
  return PLAIN_WORD.test(value) ? value : shellQuote(value);
}
