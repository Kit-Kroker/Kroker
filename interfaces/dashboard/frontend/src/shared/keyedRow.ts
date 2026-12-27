// One line of published text that reads "Key: value" (a key of at most 40
// characters, no colon) splits into a key and a value; anything else fills
// the value on its own. The wire carries no keys for decision facts or card
// rows (CR-FE-03), so the console reads them out of the text.

const KEYED = /^([^:]{1,40}): (.+)$/s

export interface KeyedRow {
  k: string
  v: string
}

export function keyedRow(text: string): KeyedRow {
  const keyed = KEYED.exec(text)
  return keyed ? { k: keyed[1], v: keyed[2] } : { k: '', v: text }
}
