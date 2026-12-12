import { describe, expect, it } from 'vitest'
import { advice, assess, measure, ReadyStreak, type Frame } from './quality'

const W = 40
const H = 30

function frame(pixel: (x: number, y: number) => number): Frame {
  const data = new Uint8ClampedArray(W * H * 4)
  for (let y = 0; y < H; y += 1) {
    for (let x = 0; x < W; x += 1) {
      const v = pixel(x, y)
      const p = (y * W + x) * 4
      data[p] = data[p + 1] = data[p + 2] = v
      data[p + 3] = 255
    }
  }
  return { width: W, height: H, data }
}

// Packet edges: a sharp checkerboard of 4 px blocks.
const sharp = frame((x, y) => ((Math.floor(x / 4) + Math.floor(y / 4)) % 2 ? 200 : 60))
// The same scene out of focus: a smooth ramp.
const blurry = frame((x) => 100 + x)
const dark = frame((x, y) => ((Math.floor(x / 4) + Math.floor(y / 4)) % 2 ? 40 : 10))
const glare = frame(() => 250)

describe('measures', () => {
  it('reads brightness', () => {
    expect(measure(glare, null).measures.brightness).toBeCloseTo(250, 0)
    expect(measure(dark, null).measures.brightness).toBeLessThan(30)
  })

  it('finds sharp edges and misses blur', () => {
    expect(measure(sharp, null).measures.sharpness).toBeGreaterThan(1000)
    expect(measure(blurry, null).measures.sharpness).toBeLessThan(1)
  })

  it('measures motion between frames', () => {
    const first = measure(sharp, null)
    expect(first.measures.motion).toBeNull()
    expect(measure(sharp, first.grey).measures.motion).toBe(0)
    const moved = frame((x, y) => ((Math.floor((x + 2) / 4) + Math.floor(y / 4)) % 2 ? 200 : 60))
    expect(measure(moved, first.grey).measures.motion).toBeGreaterThan(20)
  })
})

describe('assess', () => {
  it('is ready only when light, focus and steadiness are all fine', () => {
    const first = measure(sharp, null)
    const still = measure(sharp, first.grey).measures
    expect(assess(still)).toEqual({ light: 'ok', focus: 'ok', steady: 'ok', ready: true })
    expect(assess(first.measures).ready).toBe(false) // no previous frame yet
  })

  it('names the most important problem first', () => {
    const base = { brightness: 120, sharpness: 500, motion: 2 }
    expect(advice(assess({ ...base, brightness: 20, sharpness: 5 }))).toMatch(/Too dark/)
    expect(advice(assess({ ...base, brightness: 240 }))).toMatch(/glare/)
    expect(advice(assess({ ...base, motion: 30 }))).toBe('Hold steady')
    expect(advice(assess({ ...base, sharpness: 5 }))).toMatch(/Blurry/)
    expect(advice(assess(base))).toBe('Hold still for the beep')
  })
})

describe('ReadyStreak', () => {
  it('needs several ready frames in a row', () => {
    const streak = new ReadyStreak(3)
    expect([true, true, false, true, true].map((r) => streak.push(r))).toEqual([
      false,
      false,
      false,
      false,
      false,
    ])
    expect(streak.push(true)).toBe(true)
    streak.reset()
    expect(streak.push(true)).toBe(false)
  })
})
