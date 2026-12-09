const STATE = { IDLE: 'idle', SPEAKING: 'speaking', SEARCHING: 'searching' }

const MOODS = {
  neutral:  { mouthForm: 0.12,  browForm: 0.05,  browY: 0.05,  restEye: 1.00 },
  happy:    { mouthForm: 0.72,  browForm: 0.35,  browY: 0.45,  restEye: 0.96 },
  curious:  { mouthForm: 0.25,  browForm: 0.15,  browY: 0.55,  restEye: 1.00 },
  playful:  { mouthForm: 0.95,  browForm: 0.50,  browY: 0.65,  restEye: 0.92 },
  sleepy:   { mouthForm: -0.05, browForm: -0.10, browY: -0.20, restEye: 0.76 },
  thinking: { mouthForm: 0.08,  browForm: -0.25, browY: 0.30,  restEye: 0.94 },
}

const MOOD_POOLS = {
  [STATE.IDLE]: [
    ['happy', 0.35], ['curious', 0.25], ['playful', 0.18],
    ['neutral', 0.10], ['thinking', 0.08], ['sleepy', 0.04],
  ],
  [STATE.SPEAKING]: [
    ['happy', 0.48], ['playful', 0.24], ['curious', 0.18],
    ['neutral', 0.05], ['thinking', 0.05],
  ],
}

function pickWeightedMood(state) {
  const pool = MOOD_POOLS[state] ?? MOOD_POOLS[STATE.IDLE]
  const r = Math.random()
  let acc = 0
  for (const [key, w] of pool) {
    acc += w
    if (r < acc) return MOODS[key]
  }
  return MOODS.happy
}

// Framerate-independent exponential decay
function expDecay(current, target, halfLife, dt) {
  return target + (current - target) * Math.pow(0.5, dt / halfLife)
}

const HALF_LIFE_SPEAKING = 0.18
const HALF_LIFE_IDLE     = 0.24
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v))

export class IdleLayer {
  constructor(bus) {
    this._bus = bus
    this._time = 0

    // Biological blink with subtle L/R asymmetry & double-blinks
    this._blinkTimer       = 0
    this._blinkPhase       = 0
    this._nextBlink        = 1.8 + Math.random() * 2.5
    this._dblBlinkPending  = false
    this._dblBlinkTimer    = 0
    this._nextDblBlink     = 7 + Math.random() * 8
    this._eyeLOpenC        = 1.0
    this._eyeROpenC        = 1.0

    // Eye saccades + delayed head-follows-eyes coupling
    this._saccadeTimer = 0
    this._nextSaccade  = 0.9 + Math.random() * 1.4
    this._eyeTargetX   = 0
    this._eyeTargetY   = 0
    this._eyeX         = 0
    this._eyeY         = 0
    this._headLookX    = 0
    this._headLookY    = 0

    // Mood micro-expressions
    this._moodTimer      = 0
    this._nextMoodChange = 2.8 + Math.random() * 3.5
    this._currentMood    = MOODS.happy
    this._mouthFormC     = 0.45
    this._browFormC      = 0.20
    this._browYC         = 0.25

    // Expressive idle gestures (curious tilts, playful double-bobs, attentive shifts)
    this._gestureTimer    = 0
    this._nextGesture     = 2.6 + Math.random() * 2.8
    this._gestureType     = null   // 'tilt' | 'bob' | 'glance'
    this._gestureElapsed  = 0
    this._gestureDuration = 0
    this._gestureSign     = 1
    this._gestureAmp      = 1.0

    this._gestX = 0
    this._gestY = 0
    this._gestZ = 0

    // Speaking rhythmic nods & conversational emphasis
    this._nodPhase = 0
  }

  update(elapsed, state) {
    const bus       = this._bus
    this._time     += elapsed
    const t         = this._time
    const speaking  = state === STATE.SPEAKING
    const searching = state === STATE.SEARCHING
    const halfLife  = speaking ? HALF_LIFE_SPEAKING : HALF_LIFE_IDLE

    // ── 1. Asymmetric organic breathing (~3.8s cycle; faster inhale, relaxed exhale) ─
    const breathSpeed = speaking ? 1.75 : (searching ? 1.55 : 1.35)
    const rawBreath   = 0.5 - 0.5 * Math.cos(t * breathSpeed)
    const breath      = Math.pow(rawBreath, 1.45)
    bus.write('ParamBreath', breath, 'idle')

    // Subtle breath-linked head lift & gentle chest rhythm
    const breathLiftY = (breath - 0.5) * 3.2

    // ── 2. Expressive idle choreography (curious tilts, happy bobs, glances) ──
    let targetGestX = 0
    let targetGestY = 0
    let targetGestZ = 0

    if (searching) {
      this._gestureType = null
      // 2-phase expressive researcher choreography (~5.2s cycle):
      // Phase A (0..3.2s): Leaning in, scanning lines left-to-right intently
      // Phase B (3.2..5.2s): Curious opposite head-tilt pause ("hmm...") + cute comprehension double-nod
      const cycle = t % 5.2
      if (cycle < 3.2) {
        const p = cycle / 3.2
        targetGestX = -17.0 + 34.0 * (0.5 - 0.5 * Math.cos(p * Math.PI * 2))
        targetGestY = -13.5 + Math.sin(t * 3.4) * 3.2
        targetGestZ = 16.5 + Math.sin(t * 1.3) * 4.0
      } else {
        const p = (cycle - 3.2) / 2.0
        const env = Math.sin(p * Math.PI)
        // Opposite tilt + cute quick double-nod ("mhm, mhm!")
        targetGestX = 9.0 * env
        targetGestY = 3.5 * env + Math.sin(p * Math.PI * 4) * 5.5 * env
        targetGestZ = -17.0 * env
      }
    } else if (speaking) {
      this._gestureType = null
      this._nodPhase += elapsed * 3.2
      // Lively conversational nods & phrase emphasis turns
      targetGestX = Math.sin(t * 1.15) * 8.5 + Math.sin(t * 2.4) * 3.0
      targetGestY = Math.sin(this._nodPhase) * 5.5 + Math.sin(t * 1.4) * 2.5
      targetGestZ = Math.sin(t * 0.85) * 7.5 + Math.cos(t * 1.9) * 2.5
    } else {
      this._nodPhase = 0
      if (!this._gestureType) {
        this._gestureTimer += elapsed
        if (this._gestureTimer >= this._nextGesture) {
          this._gestureTimer   = 0
          this._nextGesture    = 3.2 + Math.random() * 3.8
          this._gestureElapsed = 0
          this._gestureSign    = Math.random() < 0.5 ? 1 : -1
          const roll = Math.random()
          if (roll < 0.45) {
            // Curious anime head tilt (makes twin-tails & hair swing cleanly)
            this._gestureType     = 'tilt'
            this._gestureDuration = 1.6 + Math.random() * 1.1
            this._gestureAmp      = 13.0 + Math.random() * 7.0
          } else if (roll < 0.78) {
            // Cheerful subtle double-bob (bounces twin-tails, bangs & ribbons)
            this._gestureType     = 'bob'
            this._gestureDuration = 1.35
            this._gestureAmp      = 6.5 + Math.random() * 3.0
          } else {
            // Playful attentive side glance + lean
            this._gestureType     = 'glance'
            this._gestureDuration = 1.8 + Math.random() * 0.9
            this._gestureAmp      = 14.0 + Math.random() * 6.0
            this._eyeTargetX      = this._gestureSign * (0.55 + Math.random() * 0.25)
            this._eyeTargetY      = 0.15 + Math.random() * 0.25
            this._nextSaccade     = this._saccadeTimer + this._gestureDuration
          }
        }
      }

      if (this._gestureType) {
        this._gestureElapsed += elapsed
        const p = this._gestureElapsed / this._gestureDuration
        if (p >= 1) {
          this._gestureType = null
        } else {
          // Smooth bell envelope (0 -> 1 -> 0)
          const env = Math.sin(p * Math.PI)
          if (this._gestureType === 'tilt') {
            targetGestZ = this._gestureSign * this._gestureAmp * env
            targetGestX = this._gestureSign * 6.5 * env
            targetGestY = 3.5 * env
          } else if (this._gestureType === 'bob') {
            // Two energetic little happy bobs
            const wave = Math.sin(p * Math.PI * 4) * env
            targetGestY = wave * this._gestureAmp
            targetGestZ = this._gestureSign * Math.sin(p * Math.PI * 2) * 7.5
          } else if (this._gestureType === 'glance') {
            targetGestX = this._gestureSign * this._gestureAmp * env
            targetGestZ = -this._gestureSign * 7.0 * env
            targetGestY = 2.5 * env
          }
        }
      }
    }

    const gestHL = speaking ? 0.14 : 0.22
    this._gestX = expDecay(this._gestX, targetGestX, gestHL, elapsed)
    this._gestY = expDecay(this._gestY, targetGestY, gestHL, elapsed)
    this._gestZ = expDecay(this._gestZ, targetGestZ, gestHL, elapsed)

    // ── 3. Eye saccades + delayed head-follows-eyes coupling ──────────────────
    if (searching) {
      const cycle = t % 5.2
      if (cycle < 3.2) {
        // Active line-by-line reading sweep with crisp line-return saccades
        const linePhase = (cycle * 1.4) % 1.0
        this._eyeTargetX = -0.82 + linePhase * 1.64
        this._eyeTargetY = -0.42 + Math.sin(t * 2.0) * 0.14
      } else {
        // Thoughtful upward-sideways pondering gaze
        this._eyeTargetX = 0.50
        this._eyeTargetY = 0.52
      }
    } else {
      this._saccadeTimer += elapsed
      if (this._saccadeTimer >= this._nextSaccade) {
        if (speaking) {
          this._eyeTargetX  = (Math.random() * 2 - 1) * 0.30
          this._eyeTargetY  = (Math.random() * 2 - 1) * 0.18
          this._nextSaccade = this._saccadeTimer + 0.75 + Math.random() * 1.0
        } else {
          const r = Math.random()
          if (r < 0.42) {
            // Direct eye contact with the viewer
            this._eyeTargetX = (Math.random() * 2 - 1) * 0.18
            this._eyeTargetY = (Math.random() * 2 - 1) * 0.12
          } else if (r < 0.72) {
            // Curious lateral glance
            this._eyeTargetX = (Math.random() < 0.5 ? 1 : -1) * (0.45 + Math.random() * 0.35)
            this._eyeTargetY = (Math.random() * 2 - 1) * 0.35
          } else {
            // Thoughtful upward glance
            this._eyeTargetX = (Math.random() * 2 - 1) * 0.45
            this._eyeTargetY = 0.45 + Math.random() * 0.35
          }
          this._nextSaccade = this._saccadeTimer + 1.2 + Math.random() * 2.0
        }
      }
    }

    const eyeHL = searching ? 0.08 : (speaking ? 0.10 : 0.12)
    this._eyeX = expDecay(this._eyeX, this._eyeTargetX, eyeHL, elapsed)
    this._eyeY = expDecay(this._eyeY, this._eyeTargetY, eyeHL, elapsed)
    bus.write('ParamEyeBallX', clamp(this._eyeX, -1, 1), 'idle')
    bus.write('ParamEyeBallY', clamp(this._eyeY, -1, 1), 'idle')

    // Eyes lead, head follows ~180ms later
    this._headLookX = expDecay(this._headLookX, this._eyeX, 0.26, elapsed)
    this._headLookY = expDecay(this._headLookY, this._eyeY, 0.26, elapsed)

    // ── 4. Multi-frequency organic sway + gesture + gaze-follow ───────────────
    // Irrational angular frequencies prevent metronomic looping.
    // Note: PhysicsSetting1/2/3 automatically drive spring-damped ParamBodyAngleX/Y/Z/Z2
    // and all 35 hair/twin-tail/arm/ribbon physics groups from ParamAngleX/Y/Z!
    const swayAmt = speaking ? 0.40 : (searching ? 0.25 : 1.0)
    const swayX   = (Math.sin(t * 0.43) * 11.5 + Math.sin(t * 0.97) * 4.2) * swayAmt
    const swayY   = (Math.sin(t * 0.29) * 4.8  + Math.sin(t * 0.71) * 2.2) * swayAmt
    const swayZ   = (Math.sin(t * 0.37) * 6.5  + Math.sin(t * 0.83) * 2.8) * swayAmt

    const angleX = clamp(swayX + this._gestX + this._headLookX * 7.0, -30, 30)
    const angleY = clamp(swayY + breathLiftY + this._gestY + this._headLookY * 4.5, -30, 30)
    const angleZ = clamp(swayZ + this._gestZ, -30, 30)

    bus.write('ParamAngleX', angleX, 'idle')
    bus.write('ParamAngleY', angleY, 'idle')
    bus.write('ParamAngleZ', angleZ, 'idle')

    // ── 5. Natural blinking with double-blinks & micro L/R asymmetry ──────────
    if (!speaking) {
      this._dblBlinkTimer += elapsed
      if (this._dblBlinkTimer >= this._nextDblBlink) {
        this._dblBlinkPending = true
        this._dblBlinkTimer   = 0
        this._nextDblBlink    = 8 + Math.random() * 10
      }
    }

    const isSleepy = this._currentMood === MOODS.sleepy
    const bspd     = speaking ? 12.0 : (isSleepy ? 6.5 : 10.5)
    this._blinkTimer += elapsed

    if (this._blinkPhase === 0 && this._blinkTimer >= this._nextBlink) {
      this._blinkPhase = 1
      this._blinkTimer = 0
    }

    const restEyeOpen = searching
      ? ((t % 5.2) < 3.2 ? 0.84 : 0.98)
      : this._currentMood.restEye
    let targetEyeL = restEyeOpen
    let targetEyeR = restEyeOpen
    let blinkDip   = 0

    if (this._blinkPhase === 1) {
      const vL = clamp(1 - this._blinkTimer * bspd, 0, 1)
      const vR = clamp(1 - Math.max(0, this._blinkTimer - 0.015) * bspd, 0, 1)
      targetEyeL = vL
      targetEyeR = vR
      blinkDip   = (1 - vL) * -0.18
      if (vL <= 0 && vR <= 0) {
        this._blinkPhase = 2
        this._blinkTimer = 0
      }
    } else if (this._blinkPhase === 2) {
      const vL = clamp(this._blinkTimer * bspd, 0, 1)
      const vR = clamp(Math.max(0, this._blinkTimer - 0.015) * bspd, 0, 1)
      targetEyeL = vL * restEyeOpen
      targetEyeR = vR * restEyeOpen
      blinkDip   = (1 - vL) * -0.14
      if (vL >= 1 && vR >= 1) {
        this._blinkPhase = 0
        this._blinkTimer = 0
        if (this._dblBlinkPending) {
          this._nextBlink       = 0.07 + Math.random() * 0.07
          this._dblBlinkPending = false
        } else if (isSleepy) {
          this._nextBlink = 1.4 + Math.random() * 1.8
        } else if (speaking) {
          this._nextBlink = 3.2 + Math.random() * 2.8
        } else {
          this._nextBlink = 2.4 + Math.random() * 3.8
        }
      }
    }

    this._eyeLOpenC = targetEyeL
    this._eyeROpenC = targetEyeR
    bus.write('ParamEyeLOpen', this._eyeLOpenC, 'idle')
    bus.write('ParamEyeROpen', this._eyeROpenC, 'idle')

    // ── 6. Mood micro-expressions & eyebrow reflexes (real Allium params) ─────
    if (searching) {
      this._currentMood = MOODS.thinking
    } else {
      this._moodTimer += elapsed
      if (this._moodTimer >= this._nextMoodChange) {
        this._moodTimer      = 0
        this._nextMoodChange = speaking ? 2.0 + Math.random() * 2.2 : 3.0 + Math.random() * 4.0
        this._currentMood    = pickWeightedMood(state)
      }
    }

    this._mouthFormC = expDecay(this._mouthFormC, this._currentMood.mouthForm, halfLife, elapsed)
    this._browFormC  = expDecay(this._browFormC,  this._currentMood.browForm,  halfLife, elapsed)
    this._browYC     = expDecay(this._browYC,     this._currentMood.browY,     halfLife, elapsed)

    const mfBoost    = speaking ? 0.22 : 0
    const eyeUpLift  = Math.max(0, this._eyeY) * 0.22
    const browYTotal = clamp(this._browYC + eyeUpLift + blinkDip, -1, 1)

    bus.write('ParamMouthForm', clamp(searching ? -0.35 : this._mouthFormC + mfBoost, -1, 1), 'idle')
    if (searching) {
      bus.write('ParamBrowLY', 0.65, 'idle')
      bus.write('ParamBrowRY', -0.40, 'idle')
      bus.write('ParamBrowLForm', 0.55, 'idle')
      bus.write('ParamBrowRForm', -0.45, 'idle')
    } else {
      bus.write('ParamBrowLY', browYTotal, 'idle')
      bus.write('ParamBrowRY', browYTotal, 'idle')
      bus.write('ParamBrowLForm', clamp(this._browFormC, -1, 1), 'idle')
      bus.write('ParamBrowRForm', clamp(this._browFormC, -1, 1), 'idle')
    }
  }
}
