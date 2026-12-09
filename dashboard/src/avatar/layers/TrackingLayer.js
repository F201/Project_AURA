export class TrackingLayer {
  constructor(bus) {
    this._bus = bus
  }

  update(mouthOpen) {
    // When actively speaking (or manually testing lip-sync), override resting expression mouth openness.
    // When silent, write at `tracking` (P2) so P4 expressions can shape open-mouth emotions freely.
    const provider = mouthOpen > 0.01 ? 'lipsync' : 'tracking'
    this._bus.write('ParamMouthOpenY', mouthOpen, provider)
  }
}
