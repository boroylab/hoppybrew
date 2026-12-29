/**
 * The pages that are nothing but a form to add or change something. A viewer
 * may only read, and gets no link to them; one opened by its address says so
 * instead of letting somebody fill in a form the server then refuses.
 */
const WRITE_PAGES = [
  /^\/batches\/newBatch$/,
  /^\/recipes\/newRecipe$/,
  /^\/ImportXML$/,
  /^\/imports\/brewfather$/,
  /^\/products\/new$/,
  /^\/products\/[^/]+\/edit$/,
  /^\/profiles\/mash\/newMash$/,
  /^\/profiles\/fermentation\/new$/,
  /^\/references\/(?!substitutes$)[^/]+$/,
]

export function isWritePage(path: string): boolean {
  const plain = path.replace(/\/+$/, '')
  return WRITE_PAGES.some((page) => page.test(plain))
}
