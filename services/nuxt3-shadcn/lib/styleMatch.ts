/**
 * The one question behind every style match (#465): how well a beer fits the
 * styles, by all its figures, its colour, its character and its own style. The
 * recipe's Style Match card and "Select Style" on the planning page both ask it,
 * so one beer has one figure.
 */
export interface StyleMatchFigures {
  og?: number | null
  fg?: number | null
  abv?: number | null
  ibu?: number | null
  ebc?: number | null
  /** The beer's own style: always in the answer, and tells ale from lager. */
  styleId?: number | null
  /** 'sour', 'roast', 'smoke': `detectRecipeCharacter`. */
  character?: string[] | null
  /** Only styles of this drink. */
  beverageType?: string | null
}

/** The address to ask, or null when there is nothing to compare by. */
export function styleMatchPath(beer: StyleMatchFigures, limit: number): string | null {
  if (!beer.og && !beer.abv && !beer.ibu) return null
  const params = new URLSearchParams()
  if (beer.og) params.append('og', beer.og.toString())
  if (beer.fg) params.append('fg', beer.fg.toString())
  if (beer.abv) params.append('abv', beer.abv.toString())
  if (beer.ibu) params.append('ibu', beer.ibu.toString())
  if (beer.ebc) params.append('ebc', beer.ebc.toString())
  if (beer.styleId) params.append('declared_style_id', beer.styleId.toString())
  if (beer.character?.length) params.append('character_signals', beer.character.join(','))
  if (beer.beverageType) params.append('beverage_type', beer.beverageType)
  params.append('limit', String(limit))
  return `/beer-styles/match-detailed?${params.toString()}`
}

/** The figure shown for a match: how sure it is, not the bare fit of the numbers. */
export const matchFigure = (match: { overall_match: number; confidence_score?: number }): number =>
  match.confidence_score ?? match.overall_match
