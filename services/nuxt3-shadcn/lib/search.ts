/** Lower case and without accents, so that "zatec" finds "Žatec" and "mnichovsky" "Mníchovský". */
export const searchable = (text: string): string =>
  text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()

/** Whether one of these fields has what was typed in a search box. */
export function matchesSearch(query: string, fields: readonly (string | null | undefined)[]): boolean {
  const wanted = searchable(query.trim())
  return fields.some((field) => !!field && searchable(field).includes(wanted))
}
