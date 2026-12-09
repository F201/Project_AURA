/**
 * AvatarRenderer tests — ParameterBus architecture
 * All GPU / PIXI / Live2D dependencies are mocked so these run in jsdom
 * without a real WebGL context or network.
 *
 * Run:  cd dashboard && npm test
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, act } from '@testing-library/react'
import { createRef } from 'react'
import { AvatarRenderer } from './AvatarRenderer'

const mockSetParameterValueById = vi.fn()
const mockExpression = vi.fn()
const mockCoreUpdate = vi.fn()
const mockLayerSetExpression = vi.fn()
const mockLayerClear = vi.fn()
const mockLayerUpdate = vi.fn()

const mockModel = {
  height: 600,
  expression: mockExpression,
  scale: { set: vi.fn(), y: 1 },
  anchor: { set: vi.fn() },
  position: { set: vi.fn() },
  internalModel: {
    coreModel: {
      setParameterValueById: mockSetParameterValueById,
      update: mockCoreUpdate,
    },
  },
}

const mockCanvas = document.createElement('canvas')

const mockApp = {
  view: mockCanvas,
  stage: { addChild: vi.fn() },
  screen: { width: 400, height: 600 },
  renderer: {
    width: 400,
    height: 600,
    resize: vi.fn((w, h) => {
      mockApp.screen.width = w
      mockApp.screen.height = h
      mockApp.renderer.width = w
      mockApp.renderer.height = h
    }),
  },
  destroy: vi.fn(),
}

vi.mock('pixi.js', () => ({
  Application: vi.fn(() => mockApp),
  Ticker: {},
}))

vi.mock('pixi-live2d-display/cubism4', () => ({
  Live2DModel: {
    registerTicker: vi.fn(),
    from: vi.fn(() => Promise.resolve(mockModel)),
  },
}))

vi.mock('../avatar/layers/ExpressionLayer.js', () => ({
  ExpressionLayer: vi.fn(() => ({
    setExpression: mockLayerSetExpression,
    clear: mockLayerClear,
    update: mockLayerUpdate,
  })),
}))

async function mountAndLoad(props = {}) {
  const ref = createRef()
  const result = render(<AvatarRenderer ref={ref} {...props} />)
  await act(async () => {})
  return { ref, ...result }
}

describe('AvatarRenderer', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders a container div and attaches canvas', async () => {
    const { container } = await mountAndLoad()
    expect(container.firstChild).toBeTruthy()
    expect(container.querySelector('canvas')).toBeTruthy()
  })

  it('wrapper div reflects width and height props and centers model', async () => {
    const { container } = await mountAndLoad({ width: 520, height: 680 })
    const div = container.firstChild
    expect(div.style.width).toBe('520px')
    expect(div.style.height).toBe('680px')
    expect(mockApp.renderer.resize).toHaveBeenCalledWith(520, 680)
    expect(mockModel.position.set).toHaveBeenCalledWith(260, 0)
  })

  it.each([
    'smile',
    'sad',
    'angry',
    'ghost',
    'ghost_nervous',
    'shadow',
    'pupil_shrink',
    'eyeshine_off',
    'wink',
  ])('setExpression delegates "%s" to ExpressionLayer', async (tag) => {
    const { ref } = await mountAndLoad()
    ref.current.setExpression([tag], 2.0)
    expect(mockLayerSetExpression).toHaveBeenCalledWith([tag], 2.0)
  })

  it('setExpression forwards multiple tags cleanly', async () => {
    const { ref } = await mountAndLoad()
    ref.current.setExpression(['smile', 'shadow'], 2.5)
    expect(mockLayerSetExpression).toHaveBeenCalledWith(['smile', 'shadow'], 2.5)
  })

  it('resetNeutral clears active expressions via ExpressionLayer', async () => {
    const { ref } = await mountAndLoad()
    ref.current.resetNeutral()
    expect(mockLayerClear).toHaveBeenCalledTimes(1)
  })

  it('setParameter forwards id and value to coreModel', async () => {
    const { ref } = await mountAndLoad()
    ref.current.setParameter('ParamMouthOpenY', 0.8)
    expect(mockSetParameterValueById).toHaveBeenCalledWith('ParamMouthOpenY', 0.8)
  })

  it('setSpeaking toggles state without throwing or triggering expressions', async () => {
    const { ref } = await mountAndLoad()
    expect(() => ref.current.setSpeaking(true)).not.toThrow()
    expect(() => ref.current.setSpeaking(false)).not.toThrow()
    expect(mockLayerSetExpression).not.toHaveBeenCalled()
  })

  it('setSearching toggles researching preset without throwing', async () => {
    const { ref } = await mountAndLoad()
    expect(() => ref.current.setSearching(true)).not.toThrow()
    expect(() => ref.current.setSearching(false)).not.toThrow()
  })

  it('setMouthOpen clamps values safely without throwing', async () => {
    const { ref } = await mountAndLoad()
    expect(() => ref.current.setMouthOpen(-1)).not.toThrow()
    expect(() => ref.current.setMouthOpen(0.5)).not.toThrow()
    expect(() => ref.current.setMouthOpen(2.5)).not.toThrow()
  })
})
