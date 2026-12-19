/**
 * Date-axis ticks for Chart.js, chosen from the chart's own width on each layout.
 *
 * A narrow chart gets a few level dates. Chart.js otherwise fits eight or more
 * by slanting them, which on a phone takes as much height as the line itself.
 * Wide charts keep the Chart.js behaviour, with `wideLimit` as their maximum.
 */
export const NARROW_CHART = 500

const widthOf = (ctx) => ctx?.chart?.width ?? Infinity
const isNarrow = (ctx) => widthOf(ctx) < NARROW_CHART
// Four dates collide below this once a second axis takes its share of the width.
const narrowLimit = (ctx) => (widthOf(ctx) < 350 ? 3 : 4)

export const dateTicks = (wideLimit = 11) => ({
  maxTicksLimit: (ctx) => (isNarrow(ctx) ? narrowLimit(ctx) : wideLimit),
  maxRotation: (ctx) => (isNarrow(ctx) ? 0 : 50),
})
