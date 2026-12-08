export const DEBUG_EXPRESSIONS = [
    { key: 'smile', label: 'Smile' },
    { key: 'wink', label: 'Wink' },
    { key: 'blush', label: 'Blush' },
    { key: 'embarrassed', label: 'Embarrassed' },
    { key: 'curious idle', label: 'Curious' },
    { key: 'sad', label: 'Sad' },
    { key: 'angry', label: 'Angry' },
    { key: 'shadow', label: 'Shadow' },
    { key: 'eyeshine_off', label: 'Deadpan' },
    { key: 'pupil_shrink', label: 'Shocked' },
    { key: 'ghost', label: 'Heart / Playful' },
    { key: 'ghost_nervous', label: 'Swirl / Nervous' },
    { key: 'pouting', label: 'Pouting' },
    { key: 'pleading', label: 'Pleading' },
    { key: 'tongue', label: 'Open / Tongue' },
]

export default function ExpressionDebugDrawer({
    open,
    onToggleOpen,
    activeExpr,
    cycling,
    avatarState,
    mouthOpen,
    onSelectExpr,
    onToggleCycle,
    onSelectState,
    onMouthChange,
}) {
    return (
        <div className="absolute top-6 left-6 z-20 flex flex-col items-start gap-2">
            <button
                type="button"
                onClick={onToggleOpen}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold border shadow-sm backdrop-blur-md transition-all cursor-pointer ${
                    open
                        ? 'bg-slate-900 text-white border-slate-900'
                        : 'bg-white/90 text-slate-600 border-slate-200 hover:text-slate-900 hover:border-slate-300'
                }`}
                title="Toggle expression debug panel"
            >
                <span className="material-icons-round text-sm">tune</span>
                <span>Debug</span>
            </button>

            {open && (
                <div className="w-72 max-h-[76vh] overflow-y-auto rounded-2xl bg-white/95 border border-slate-200 shadow-xl backdrop-blur-md p-4 flex flex-col gap-3.5 text-slate-700">
                    <div className="flex items-center justify-between">
                        <span className="text-[11px] font-black uppercase tracking-[0.18em] text-slate-400">
                            Expressions ({DEBUG_EXPRESSIONS.length})
                        </span>
                        <div className="flex items-center gap-1.5">
                            <button
                                type="button"
                                onClick={onToggleCycle}
                                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold transition-all cursor-pointer ${
                                    cycling ? 'bg-red-500 text-white' : 'bg-[#f97316] text-white hover:bg-[#ea580c]'
                                }`}
                            >
                                <span className="material-icons-round text-xs">{cycling ? 'stop' : 'play_arrow'}</span>
                                {cycling ? 'Stop' : 'Cycle All'}
                            </button>
                            <button
                                type="button"
                                onClick={() => onSelectExpr('neutral')}
                                className="p-1 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 transition-all cursor-pointer"
                                title="Reset to neutral"
                            >
                                <span className="material-icons-round text-xs">restart_alt</span>
                            </button>
                        </div>
                    </div>

                    <div className="grid grid-cols-2 gap-1.5">
                        {DEBUG_EXPRESSIONS.map((item) => (
                            <button
                                key={item.key}
                                type="button"
                                onClick={() => onSelectExpr(item.key)}
                                className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold text-left border transition-all cursor-pointer truncate ${
                                    activeExpr === item.key
                                        ? 'bg-[#f97316] text-white border-[#f97316] shadow-sm'
                                        : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-orange-300 hover:bg-orange-50/50'
                                }`}
                                title={item.key}
                            >
                                {item.label}
                            </button>
                        ))}
                    </div>

                    <div className="border-t border-slate-100 pt-3 flex flex-col gap-2">
                        <span className="text-[11px] font-black uppercase tracking-[0.18em] text-slate-400">
                            Avatar State
                        </span>
                        <div className="grid grid-cols-3 gap-1.5">
                            {['idle', 'speaking', 'searching'].map((st) => (
                                <button
                                    key={st}
                                    type="button"
                                    onClick={() => onSelectState(st)}
                                    className={`px-2 py-1 rounded-lg text-[11px] font-bold capitalize border transition-all cursor-pointer ${
                                        avatarState === st
                                            ? 'bg-slate-900 text-white border-slate-900'
                                            : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                                    }`}
                                >
                                    {st}
                                </button>
                            ))}
                        </div>
                    </div>

                    <div className="border-t border-slate-100 pt-3 flex flex-col gap-1.5">
                        <div className="flex items-center justify-between">
                            <span className="text-[11px] font-black uppercase tracking-[0.18em] text-slate-400">
                                Mouth Open
                            </span>
                            <span className="text-[11px] font-mono font-bold text-[#f97316]">
                                {mouthOpen.toFixed(2)}
                            </span>
                        </div>
                        <input
                            type="range"
                            min="0"
                            max="1"
                            step="0.05"
                            value={mouthOpen}
                            onChange={(e) => onMouthChange(parseFloat(e.target.value))}
                            className="w-full h-1.5 bg-slate-200 rounded-full appearance-none cursor-pointer accent-[#f97316]"
                        />
                    </div>
                </div>
            )}
        </div>
    )
}
