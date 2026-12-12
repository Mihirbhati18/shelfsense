/**
 * Live photo checks, run on small frames from the camera before taking a photo.
 *
 * - light: mean brightness (0-255) of the frame
 * - sharpness: variance of a 4-neighbour Laplacian on grey values; blurry
 *   frames have few strong edges, so the variance is low
 * - motion: mean absolute difference from the previous frame; a moving phone
 *   changes many pixels between frames
 *
 * Thresholds are starting values for phone cameras at 160 px wide and are
 * meant to be tuned on real shop photos.
 */

export interface Frame {
  width: number
  height: number
  data: Uint8ClampedArray // RGBA, as from CanvasRenderingContext2D.getImageData
}

export interface Measures {
  brightness: number
  sharpness: number
  motion: number | null // null for the first frame
}

export type Check = 'ok' | 'low' | 'high'

export interface Assessment {
  light: Check // low = too dark, high = glare or washed out
  focus: Check // low = blurry
  steady: Check // low = moving
  ready: boolean
}

export const THRESHOLDS = {
  darkBelow: 55,
  brightAbove: 225,
  blurBelow: 60,
  movingAbove: 10,
}

export function grey(frame: Frame): Float32Array {
  const out = new Float32Array(frame.width * frame.height)
  for (let i = 0, p = 0; i < out.length; i += 1, p += 4) {
    // Rec. 601 luma, as cameras and OpenCV use.
    out[i] = 0.299 * frame.data[p] + 0.587 * frame.data[p + 1] + 0.114 * frame.data[p + 2]
  }
  return out
}

export function brightness(g: Float32Array): number {
  let sum = 0
  for (const v of g) sum += v
  return g.length ? sum / g.length : 0
}

export function sharpness(g: Float32Array, width: number, height: number): number {
  let sum = 0
  let sumSq = 0
  let n = 0
  for (let y = 1; y < height - 1; y += 1) {
    for (let x = 1; x < width - 1; x += 1) {
      const i = y * width + x
      const lap = g[i - width] + g[i + width] + g[i - 1] + g[i + 1] - 4 * g[i]
      sum += lap
      sumSq += lap * lap
      n += 1
    }
  }
  if (n === 0) return 0
  const mean = sum / n
  return sumSq / n - mean * mean
}

export function motion(g: Float32Array, previous: Float32Array | null): number | null {
  if (!previous || previous.length !== g.length) return null
  let diff = 0
  for (let i = 0; i < g.length; i += 1) diff += Math.abs(g[i] - previous[i])
  return diff / g.length
}

export function measure(frame: Frame, previousGrey: Float32Array | null) {
  const g = grey(frame)
  return {
    grey: g,
    measures: {
      brightness: brightness(g),
      sharpness: sharpness(g, frame.width, frame.height),
      motion: motion(g, previousGrey),
    } satisfies Measures,
  }
}

export function assess(m: Measures, t = THRESHOLDS): Assessment {
  const light: Check =
    m.brightness < t.darkBelow ? 'low' : m.brightness > t.brightAbove ? 'high' : 'ok'
  const focus: Check = m.sharpness < t.blurBelow ? 'low' : 'ok'
  const steady: Check = m.motion === null || m.motion > t.movingAbove ? 'low' : 'ok'
  return { light, focus, steady, ready: light === 'ok' && focus === 'ok' && steady === 'ok' }
}

/** The one instruction to show, most important problem first. */
export function advice(a: Assessment): string {
  if (a.light === 'low') return 'Too dark: turn on a light'
  if (a.light === 'high') return 'Too bright: step to the side to avoid glare'
  if (a.steady === 'low') return 'Hold steady'
  if (a.focus === 'low') return 'Blurry: come a little closer'
  return 'Hold still for the beep'
}

/**
 * Auto-capture fires after the frame has been ready for `needed` checks in a
 * row, so one lucky sharp frame while moving does not trigger it.
 */
export class ReadyStreak {
  private count = 0
  private readonly needed: number

  constructor(needed = 4) {
    this.needed = needed
  }

  push(ready: boolean): boolean {
    this.count = ready ? this.count + 1 : 0
    return this.count >= this.needed
  }

  reset() {
    this.count = 0
  }
}
