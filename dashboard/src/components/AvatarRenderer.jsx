/**
 * AvatarRenderer — Live2D Cubism 4 renderer powered by ParameterBus.
 *
 * Loads the custom AURA-ASE model when present locally (`/models/aura-ase/aura.model3.json`),
 * and gracefully falls back to the bundled model (`/models/hutao/Hu Tao.model3.json`) on clean
 * clones so teammates never hit a broken avatar canvas.
 *
 * Ref API:
 *   setExpression(names[], duration)
 *   setSpeaking(bool)
 *   setSearching(bool)
 *   setMouthOpen(0–1)
 *   setParameter(id, value)
 *   resetNeutral()
 */

import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react'
import * as PIXI from 'pixi.js'
import { Live2DModel } from 'pixi-live2d-display/cubism4'

import { ParameterBus } from '../avatar/ParameterBus.js'
import { PHYSICS_OUTPUT_PARAMS } from '../avatar/PhysicsOutputParams.js'
import { IdleLayer } from '../avatar/layers/IdleLayer.js'
import { TrackingLayer } from '../avatar/layers/TrackingLayer.js'
import { ExpressionLayer } from '../avatar/layers/ExpressionLayer.js'

Live2DModel.registerTicker(PIXI.Ticker)

const PRIMARY_MODEL_URL  = '/models/aura-ase/aura.model3.json'
const FALLBACK_MODEL_URL = '/models/hutao/Hu Tao.model3.json'

const EXPRESSION_FILES = {
  shadow: 'Shadow.exp3.json',
  pupil_shrink: 'SwirlEyes.exp3.json',
  ghost: 'HeartEyes.exp3.json',
  ghost_nervous: 'SwirlEyes.exp3.json',
}

// Persistent appearance overrides applied when AURA-ASE is active (bagless twin-tail look)
const AURA_APPEARANCE_PARAMS = { jkbao: 1.0 }

const STATE = { IDLE: 'idle', SPEAKING: 'speaking', SEARCHING: 'searching' }

// ── Module-scoped singleton ────────────────────────────────────────────────────
let _app = null
let _model = null
let _loaded = false
let _mouthOpen = 0
let _state = STATE.IDLE
let _bus = null
let _idleLayer = null
let _trackingLayer = null
let _expressionLayer = null
let _modelBaseHeight = null

function createAnimeBlushTexture() {
  try {
    if (typeof document === 'undefined' || !PIXI.Texture?.from) return null
    const w = 256, h = 128
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    const ctx = canvas.getContext('2d')
    if (!ctx) return null

    ctx.save()
    ctx.translate(w * 0.5, h * 0.5)
    ctx.scale(1.0, 0.52)
    const grad = ctx.createRadialGradient(0, 0, 6, 0, 0, w * 0.44)
    grad.addColorStop(0.0,  'rgba(255, 118, 144, 0.42)')
    grad.addColorStop(0.45, 'rgba(255, 140, 162, 0.22)')
    grad.addColorStop(0.78, 'rgba(255, 165, 182, 0.05)')
    grad.addColorStop(1.0,  'rgba(255, 180, 194, 0.0)')
    ctx.fillStyle = grad
    ctx.beginPath()
    ctx.arc(0, 0, w * 0.44, 0, Math.PI * 2)
    ctx.fill()
    ctx.restore()

    ctx.save()
    ctx.strokeStyle = 'rgba(232, 82, 114, 0.34)'
    ctx.lineWidth = 3.8
    ctx.lineCap = 'round'
    for (const ox of [-30, 0, 30]) {
      ctx.beginPath()
      ctx.moveTo(w * 0.5 + ox + 8, h * 0.34)
      ctx.lineTo(w * 0.5 + ox - 8, h * 0.68)
      ctx.stroke()
    }
    ctx.restore()

    return PIXI.Texture.from(canvas)
  } catch {
    return null
  }
}

function getPartDrawableIndices(core, partId) {
  const partIndex = core.getPartIndex ? core.getPartIndex(partId) : -1
  const parentParts = core._model?.drawables?.parentPartIndices
  if (partIndex < 0 || !parentParts) return []
  const indices = []
  for (let i = 0; i < parentParts.length; i++) {
    if (parentParts[i] === partIndex) indices.push(i)
  }
  return indices
}

function getAggregateBounds(internalModel, indices) {
  if (!indices?.length || !internalModel.getDrawableBounds) return null
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  const tmp = new PIXI.Rectangle()
  for (const idx of indices) {
    const b = internalModel.getDrawableBounds(idx, tmp)
    if (!b || b.width <= 0 || b.height <= 0) continue
    if (b.x < minX) minX = b.x
    if (b.y < minY) minY = b.y
    if (b.x + b.width > maxX) maxX = b.x + b.width
    if (b.y + b.height > maxY) maxY = b.y + b.height
  }
  return Number.isFinite(minX) ? { x: minX, y: minY, width: maxX - minX, height: maxY - minY } : null
}

function layoutModel(width, height) {
  if (!_app || !_model) return
  const baseH = _modelBaseHeight || (_model.height / (_model.scale.y || 1))
  _modelBaseHeight = baseH
  _model.scale.set((height / baseH) * 1.4)
  _model.anchor.set(0.5, 0.0)
  _model.position.set(width * 0.5, 0)
}

function resizeSingleton(width, height) {
  if (!_app) return
  if (_app.screen.width !== width || _app.screen.height !== height) {
    _app.renderer.resize(width, height)
  }
  layoutModel(width, height)
}

function loadLive2DWithFallback() {
  return Live2DModel.from(PRIMARY_MODEL_URL, { autoInteract: false })
    .then((model) => ({ model, isAuraAse: true }))
    .catch(() =>
      Live2DModel.from(FALLBACK_MODEL_URL, { autoInteract: false })
        .then((model) => ({ model, isAuraAse: false }))
    )
}

function initSingleton(width, height) {
  if (_app) {
    resizeSingleton(width, height)
    return
  }

  _app = new PIXI.Application({
    backgroundAlpha: 0,
    width,
    height,
    antialias: true,
    resolution: window.devicePixelRatio || 2,
    autoDensity: true,
  })

  loadLive2DWithFallback()
    .then(({ model, isAuraAse }) => {
      _model = model
      _modelBaseHeight = model.height
      _app.stage.addChild(model)
      layoutModel(_app.screen.width, _app.screen.height)

      const internalModel = model.internalModel
      const core = internalModel.coreModel
      const origCoreUpdate = core.update.bind(core)

      // Neutralise SDK built-in expression/breath/blink so ParameterBus owns motion cleanly.
      _model.expression(null)
      internalModel.breath = null
      internalModel.eyeBlink = null

      _bus = new ParameterBus(PHYSICS_OUTPUT_PARAMS)
      _idleLayer = new IdleLayer(_bus)
      _trackingLayer = new TrackingLayer(_bus)
      _expressionLayer = new ExpressionLayer(_bus, EXPRESSION_FILES)

      // Head-tracked anime cheek blush (locked to live left/right eye meshes)
      let blushTarget = 0
      let blushCurrent = 0
      let searchWeight = 0
      let searchClock = 0
      const eyeLDrawables = getPartDrawableIndices(core, 'Part22')
      const eyeRDrawables = getPartDrawableIndices(core, 'Part23')
      const blushTex = createAnimeBlushTexture()
      let blushLayer = null
      let cheekL = null
      let cheekR = null
      try {
        if (blushTex && typeof model.addChild === 'function' && PIXI.Container && PIXI.Sprite) {
          blushLayer = new PIXI.Container()
          blushLayer.visible = false
          cheekL = new PIXI.Sprite(blushTex)
          cheekR = new PIXI.Sprite(blushTex)
          for (const sp of [cheekL, cheekR]) {
            sp.anchor.set(0.5, 0.5)
            if (PIXI.BLEND_MODES?.NORMAL != null) sp.blendMode = PIXI.BLEND_MODES.NORMAL
            blushLayer.addChild(sp)
          }
          model.addChild(blushLayer)
        }
      } catch {
        blushLayer = null
      }

      const busCore = {
        setParameterValueById(id, val) {
          if (id === 'ParamCheekBlush') {
            blushTarget = Math.max(0, Math.min(1, val))
            return
          }
          core.setParameterValueById(id, val)
        },
      }

      // Hook `updateNaturalMovements` (runs AFTER saveParameters & BEFORE physics.evaluate)
      // so all 35 physics groups receive live velocity and toggled expression params auto-reset.
      internalModel.updateNaturalMovements = function (dtMs) {
        const elapsed = Math.min(Math.max((dtMs || 16.67) / 1000, 0.001), 0.1)

        blushTarget = 0
        if (isAuraAse) {
          for (const [paramId, val] of Object.entries(AURA_APPEARANCE_PARAMS)) {
            _bus.write(paramId, val, 'idle')
          }
        }
        _idleLayer.update(elapsed, _state)
        _trackingLayer.update(_mouthOpen)
        _expressionLayer.update(elapsed)
        _bus.flush(busCore)

        blushCurrent += (blushTarget - blushCurrent) * (1 - Math.pow(0.5, elapsed / 0.12))
        const searchGoal = _state === STATE.SEARCHING ? 1 : 0
        searchWeight += (searchGoal - searchWeight) * (1 - Math.pow(0.5, elapsed / 0.24))
        if (searchWeight > 0.005) searchClock += elapsed
      }

      // Apply subtle searching body language before core update, then align cheek blush sprites.
      core.update = function () {
        if (searchWeight > 0.005) {
          const w = searchWeight
          const t = searchClock
          if (core.addParameterValueById) {
            core.addParameterValueById('ParamBodyAngleX', Math.sin(t * 1.15) * 8.5 * w)
            core.addParameterValueById('ParamBodyAngleY', (-6.0 + Math.sin(t * 2.5) * 3.2) * w)
            core.addParameterValueById('ParamBodyAngleZ', Math.sin(t * 0.95 + 0.5) * 7.0 * w)
            core.addParameterValueById('ParamBodyAngleZ2', Math.sin(t * 1.15) * 8.5 * w)
            core.addParameterValueById('Param',  Math.sin(t * 2.1) * 9.0 * w)
            core.addParameterValueById('Param2', Math.cos(t * 2.1) * 6.0 * w)
            core.addParameterValueById('Param5', -Math.sin(t * 2.1 + 0.7) * 9.0 * w)
            core.addParameterValueById('Param6', Math.cos(t * 2.1 + 0.7) * 5.0 * w)
          }
          if (_app && _model && _modelBaseHeight) {
            const baseScale = (_app.screen.height / _modelBaseHeight) * 1.4
            _model.scale.set(baseScale * (1 + 0.045 * w))
            _model.position.set(_app.screen.width * 0.5 + Math.sin(t * 1.15) * 10 * w, 8 * w)
          }
        } else if (_app && _model && _modelBaseHeight) {
          const baseScale = (_app.screen.height / _modelBaseHeight) * 1.4
          if (Math.abs(_model.scale.x - baseScale) > 0.0005 || Math.abs(_model.position.y) > 0.2) {
            _model.scale.set(baseScale)
            _model.position.set(_app.screen.width * 0.5, 0)
          }
        }

        origCoreUpdate()
        if (!blushLayer || !cheekL || !cheekR) return
        if (blushCurrent < 0.01) {
          blushLayer.visible = false
          return
        }
        const bL = getAggregateBounds(internalModel, eyeLDrawables)
        const bR = getAggregateBounds(internalModel, eyeRDrawables)
        if (!bL || !bR) {
          blushLayer.visible = false
          return
        }

        const cxL = bL.x + bL.width * 0.5, cyL = bL.y + bL.height * 0.5
        const cxR = bR.x + bR.width * 0.5, cyR = bR.y + bR.height * 0.5
        const leftFirst = cxL <= cxR
        const p1x = leftFirst ? cxL : cxR, p1y = leftFirst ? cyL : cyR
        const p2x = leftFirst ? cxR : cxL, p2y = leftFirst ? cyR : cyL

        const rot = Math.atan2(p2y - p1y, p2x - p1x)
        const eyeSpan = Math.hypot(p2x - p1x, p2y - p1y)
        if (eyeSpan < 10) return

        const downX = -Math.sin(rot), downY = Math.cos(rot)
        const dirX = Math.cos(rot), dirY = Math.sin(rot)
        const drop = eyeSpan * 0.30, outShift = eyeSpan * 0.04
        const posL = internalModel.localTransform.apply(new PIXI.Point(p1x + downX * drop - dirX * outShift, p1y + downY * drop - dirY * outShift))
        const posR = internalModel.localTransform.apply(new PIXI.Point(p2x + downX * drop + dirX * outShift, p2y + downY * drop + dirY * outShift))
        const ltScale = Math.hypot(internalModel.localTransform.a, internalModel.localTransform.b) || 1
        const blushW = eyeSpan * 0.52 * ltScale
        const blushH = eyeSpan * 0.27 * ltScale

        for (const [sp, pos] of [[cheekL, posL], [cheekR, posR]]) {
          sp.position.set(pos.x, pos.y)
          sp.width = blushW
          sp.height = blushH
          sp.rotation = rot
          sp.alpha = blushCurrent
        }
        blushLayer.visible = true
      }

      _loaded = true
    })
    .catch((err) => console.error('[AvatarRenderer] Failed to load Live2D model:', err))
}

export const AvatarRenderer = forwardRef(function AvatarRenderer(props, ref) {
  const { width = 400, height = 600 } = props
  const containerRef = useRef(null)

  useEffect(() => {
    initSingleton(width, height)
    const container = containerRef.current
    if (container && _app) container.appendChild(_app.view)
    return () => {
      if (container && _app && _app.view.parentNode === container)
        container.removeChild(_app.view)
    }
  }, [width, height])

  useImperativeHandle(ref, () => ({
    setExpression(names, duration) {
      if (!_loaded || !_model) return
      _expressionLayer.setExpression(names, duration)
    },
    setSpeaking(active) {
      if (active) _state = STATE.SPEAKING
      else if (_state === STATE.SPEAKING) _state = STATE.IDLE
    },
    setSearching(active) {
      if (active) _state = STATE.SEARCHING
      else if (_state === STATE.SEARCHING) _state = STATE.IDLE
    },
    setParameter(name, value) {
      _model?.internalModel.coreModel.setParameterValueById(name, value)
    },
    resetNeutral() {
      _expressionLayer?.clear()
    },
    setMouthOpen(v) {
      _mouthOpen = Math.max(0, Math.min(1, v))
    },
  }), [])

  return (
    <div
      ref={containerRef}
      style={{ width, height, display: 'block', overflow: 'hidden' }}
    />
  )
})
