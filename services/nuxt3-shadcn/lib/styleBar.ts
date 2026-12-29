/**
 * Where a style's range and the recipe's figure sit on one bar, in percent.
 *
 * Both are placed on the same scale. They had one each (#251): a 5.5 % beer in
 * a 5 to 6 % style had its band at 33 to 40 % of the bar and its marker at 55 %.
 * The scale grows for a style or a figure beyond its usual ends, so nothing
 * outside the band is ever drawn at its edge as if it were inside.
 *
 * A style with one limit only ("8 % and up") has a band to that end of the bar.
 * A range the style does not state has no band, and a figure the recipe does
 * not have no marker (#229).
 */
export interface StyleLimits {
  /** Null for a style that gives only the other limit. */
  min: number | null
  max: number | null
}

export interface StyleBar {
  band: { left: number; width: number } | null
  marker: number | null
}

export function styleBar(
  figure: number | null,
  range: StyleLimits | null,
  scale: readonly [number, number]
): StyleBar {
  const drawn = [figure, range?.min, range?.max].filter((value) => value != null)
  const low = Math.min(scale[0], ...drawn)
  const high = Math.max(scale[1], ...drawn)
  const at = (value: number) => ((value - low) / (high - low)) * 100
  return {
    band: range && { left: at(range.min ?? low), width: at(range.max ?? high) - at(range.min ?? low) },
    marker: figure == null ? null : at(figure),
  }
}
