import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

// jsdom has no scrolling. Current Chrome returns a promise here, so the stand-in does too:
// an effect that returns it by accident then fails in the tests as it does in the browser.
beforeEach(() => {
  vi.stubGlobal('scrollTo', () => Promise.resolve())
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  localStorage.clear()
})
