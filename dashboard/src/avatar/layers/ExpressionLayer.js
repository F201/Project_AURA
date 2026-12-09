import { EXPRESSION_DESCRIPTORS } from '../ExpressionDescriptors.js'
import { EXPRESSION_FADE_TIMES, DEFAULT_FADE } from '../ExpressionFadeTimes.js'

const MODEL_BASE = '/models/aura-ase/'

// Smooth cubic ease-out for responsive, organic expression transitions
const easeOutCubic = (t) => 1 - Math.pow(1 - Math.max(0, Math.min(1, t)), 3)

export class ExpressionLayer {
  constructor(bus, expressionFiles) {
    this._bus = bus
    this._expressionFiles = expressionFiles

    this._activeParams = []
    this._fadeIn = 1
    this._fadeInDuration = DEFAULT_FADE
    this._fadeOutDuration = DEFAULT_FADE
    this._fadeOut = 1
    this._fadingOut = false
    this._active = false
    this._timer = null
    this._fadeOutTimer = null
    this._seq = 0   // incremented to cancel stale async loads
  }

  async setExpression(names, duration) {
    const seq = ++this._seq
    this._cancel()

    if (!Array.isArray(names) || names.length === 0 || names.includes('neutral')) {
      return
    }

    const allParams = []
    let fade = null

    for (const name of names) {
      // Static descriptor takes priority over file lookup
      if (EXPRESSION_DESCRIPTORS[name]) {
        const desc = EXPRESSION_DESCRIPTORS[name]
        allParams.push(...desc.Parameters)
        if (desc.fade != null) {
          fade = fade == null ? desc.fade : Math.min(fade, desc.fade)
        }
        continue
      }
      const file = this._expressionFiles[name]
      if (!file) continue
      try {
        const resp = await fetch(MODEL_BASE + file)
        if (seq !== this._seq) return
        const desc = await resp.json()
        if (seq !== this._seq) return
        if (Array.isArray(desc.Parameters)) allParams.push(...desc.Parameters)
        const baseName = file.replace('.exp3.json', '')
        if (EXPRESSION_FADE_TIMES[baseName] != null) {
          fade = fade == null ? EXPRESSION_FADE_TIMES[baseName] : Math.max(fade, EXPRESSION_FADE_TIMES[baseName])
        }
      } catch {
        // fetch errors are non-fatal; expression simply has no params from this file
      }
    }

    if (seq !== this._seq) return

    const finalFade = fade ?? DEFAULT_FADE
    this._activeParams = allParams
    this._fadeInDuration = finalFade
    this._fadeOutDuration = Math.max(finalFade, 0.25)
    this._fadeIn = 0
    this._fadeOut = 1
    this._fadingOut = false
    this._active = true

    this._timer = setTimeout(() => {
      if (seq !== this._seq) return
      this._fadingOut = true
      this._fadeOutTimer = setTimeout(() => {
        if (seq !== this._seq) return
        this._active = false
        this._bus.clearProvider('expression')
      }, this._fadeOutDuration * 1000)
    }, duration * 1000)
  }

  update(elapsed) {
    if (!this._active || this._activeParams.length === 0) return

    let scale
    if (!this._fadingOut) {
      this._fadeIn = Math.min(this._fadeIn + elapsed / this._fadeInDuration, 1)
      scale = easeOutCubic(this._fadeIn)
    } else {
      this._fadeOut = Math.max(this._fadeOut - elapsed / this._fadeOutDuration, 0)
      scale = easeOutCubic(this._fadeOut)
    }

    for (const p of this._activeParams) {
      // Blend-aware fade:
      // - Multiply interpolates toward 1.0
      // - EyeOpen Override interpolates from natural open (1.0) toward target so eyes close/open smoothly
      // - All other Override/Add params interpolate from 0.0 toward target
      let fadedValue
      if (p.Blend === 'Multiply') {
        fadedValue = 1.0 + (p.Value - 1.0) * scale
      } else if (
        (p.Id === 'ParamEyeLOpen' || p.Id === 'ParamEyeROpen') &&
        (p.Blend ?? 'Override') === 'Override'
      ) {
        fadedValue = 1.0 + (p.Value - 1.0) * scale
      } else {
        fadedValue = p.Value * scale
      }
      this._bus.write(p.Id, fadedValue, 'expression', p.Blend ?? 'Override')
    }
  }

  get isActive() { return this._active }

  clear() {
    ++this._seq
    this._cancel()
  }

  _cancel() {
    clearTimeout(this._timer)
    clearTimeout(this._fadeOutTimer)
    this._active = false
    this._bus.clearProvider('expression')
  }
}
