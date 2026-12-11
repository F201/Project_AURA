import { useState, useEffect, useRef, useCallback } from 'react'
import { AvatarRenderer } from './AvatarRenderer'
import AvatarCues from './AvatarCues'
import ExpressionDebugDrawer, { DEBUG_EXPRESSIONS } from './ExpressionDebugDrawer'
import { getOrCreateIdentity } from '../lib/user'

const STT_LANG_OPTIONS = [
    { value: 'id', label: 'ID', title: 'Speech Recognition: Bahasa Indonesia' },
    { value: 'en', label: 'EN', title: 'Speech Recognition: English' },
    { value: 'auto', label: 'Auto', title: 'Speech Recognition: Auto (ID / EN)' },
]

export default function CallOverlay({ onClose, conversationId }) {
    const [status, setStatus] = useState('connecting')
    const [voiceActivity, setVoiceActivity] = useState('idle') // 'idle' | 'loading_voice' | 'searching'
    const [voiceStatusMsg, setVoiceStatusMsg] = useState('')
    const [elapsed, setElapsed] = useState(0)
    const [muted, setMuted] = useState(false)
    const [debugOpen, setDebugOpen] = useState(false)
    const [activeDebugExpr, setActiveDebugExpr] = useState('neutral')
    const [debugState, setDebugState] = useState('idle')
    const [debugMouth, setDebugMouth] = useState(0)
    const [cycling, setCycling] = useState(false)
    const [activeCueExpr, setActiveCueExpr] = useState(null)
    const [chatHistory, setChatHistory] = useState([])
    const [chatOpen, setChatOpen] = useState(true)
    const [sttLang, setSttLang] = useState(() => {
        try {
            const saved = localStorage.getItem('aura_stt_language')
            return ['id', 'en', 'auto'].includes(saved) ? saved : 'id'
        } catch {
            return 'id'
        }
    })
    const [viewport, setViewport] = useState(() => ({
        width: window.innerWidth,
        height: window.innerHeight,
    }))

    const sttLangRef = useRef(sttLang)
    const roomRef = useRef(null)
    const timerRef = useRef(null)
    const cycleTimerRef = useRef(null)
    const cueTimerRef = useRef(null)
    const avatarRef = useRef(null)
    const audioCtxRef = useRef(null)
    const analyserRef = useRef(null)
    const lipRafRef = useRef(null)
    const speakTimeoutRef = useRef(null)
    const chatEndRef = useRef(null)
    const sessionRoomRef = useRef(`aura-room-${Date.now()}`)

    useEffect(() => {
        if (chatOpen) {
            chatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
        }
    }, [chatHistory, chatOpen])

    useEffect(() => {
        const onResize = () => setViewport({ width: window.innerWidth, height: window.innerHeight })
        window.addEventListener('resize', onResize)
        return () => window.removeEventListener('resize', onResize)
    }, [])

    const cleanup = useCallback(() => {
        if (timerRef.current) clearInterval(timerRef.current)
        if (cycleTimerRef.current) { clearInterval(cycleTimerRef.current); cycleTimerRef.current = null }
        if (cueTimerRef.current) { clearTimeout(cueTimerRef.current); cueTimerRef.current = null }
        if (lipRafRef.current) cancelAnimationFrame(lipRafRef.current)
        if (speakTimeoutRef.current) { clearTimeout(speakTimeoutRef.current); speakTimeoutRef.current = null }
        if (audioCtxRef.current) { audioCtxRef.current.close().catch(() => {}); audioCtxRef.current = null }
        if (roomRef.current) { roomRef.current.disconnect(); roomRef.current = null }
        document.getElementById('aura-agent-audio')?.remove()
    }, [])

    useEffect(() => {
        let cancelled = false
        const ctx = new AudioContext()
        audioCtxRef.current = ctx
        ctx.resume().catch(() => {})

        const connect = async () => {
            try {
                const { Room, RoomEvent, Track } = await import('livekit-client')
                const identity = getOrCreateIdentity()
                let url = `http://${window.location.hostname}:8082/getToken?room=${encodeURIComponent(sessionRoomRef.current)}&identity=${encodeURIComponent(identity)}`
                if (conversationId) url += `&conversation_id=${encodeURIComponent(conversationId)}`

                const res = await fetch(url)
                if (!res.ok) throw new Error(`Token server error: ${res.status}`)
                const { token, url: lkUrl } = await res.json()
                if (cancelled) return

                const room = new Room()
                roomRef.current = room

                room.on(RoomEvent.TrackSubscribed, (track) => {
                    if (track.kind !== Track.Kind.Audio) return
                    const el = track.attach()
                    el.id = 'aura-agent-audio'
                    document.body.appendChild(el)

                    const analyser = ctx.createAnalyser()
                    analyser.fftSize = 2048
                    analyser.smoothingTimeConstant = 0.8
                    ctx.createMediaStreamSource(new MediaStream([track.mediaStreamTrack])).connect(analyser)
                    analyserRef.current = analyser

                    const buf = new Float32Array(analyser.fftSize)
                    const tick = () => {
                        if (cancelled) return
                        lipRafRef.current = requestAnimationFrame(tick)
                        analyser.getFloatTimeDomainData(buf)
                        let sum = 0
                        for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i]
                        const rms = Math.sqrt(sum / buf.length)
                        const active = rms > 0.008
                        avatarRef.current?.setMouthOpen(active ? Math.min(0.55, rms * 10) : 0)

                        if (active) {
                            if (speakTimeoutRef.current) { clearTimeout(speakTimeoutRef.current); speakTimeoutRef.current = null }
                            avatarRef.current?.setSearching(false)
                            avatarRef.current?.setSpeaking(true)
                            setVoiceActivity('idle')
                            setVoiceStatusMsg('')
                        } else if (!speakTimeoutRef.current) {
                            speakTimeoutRef.current = setTimeout(() => {
                                avatarRef.current?.setSpeaking(false)
                                speakTimeoutRef.current = null
                            }, 500)
                        }
                    }
                    tick()
                })

                room.on(RoomEvent.TrackUnsubscribed, (track) => {
                    track.detach().forEach((el) => el.remove())
                })

                room.on(RoomEvent.DataReceived, (payload) => {
                    try {
                        const msg = JSON.parse(new TextDecoder().decode(payload))
                        if (msg.type === 'expression') {
                            avatarRef.current?.setExpression(msg.expressions, msg.duration)
                            const firstExpr = Array.isArray(msg.expressions) ? msg.expressions[0] : null
                            if (cueTimerRef.current) clearTimeout(cueTimerRef.current)
                            if (firstExpr && firstExpr !== 'neutral') {
                                setActiveCueExpr(firstExpr)
                                const ms = Math.max(1500, (Number(msg.duration) || 4.5) * 1000)
                                cueTimerRef.current = setTimeout(() => setActiveCueExpr(null), ms)
                            } else {
                                setActiveCueExpr(null)
                            }
                        } else if (msg.type === 'voice_status') {
                            if (msg.state === 'searching') {
                                setVoiceActivity('searching')
                                setVoiceStatusMsg(msg.message || 'Researching...')
                                avatarRef.current?.setSearching(true)
                            } else if (msg.state === 'loading_voice') {
                                setVoiceActivity('loading_voice')
                                setVoiceStatusMsg(msg.message || 'Loading voice & CUDA graphs...')
                                avatarRef.current?.setSearching(false)
                            } else if (msg.state === 'ready') {
                                setVoiceActivity('idle')
                                setVoiceStatusMsg('')
                                avatarRef.current?.setSearching(false)
                            }
                        } else if (msg.type === 'transcript') {
                            const text = (msg.text || '').trim()
                            if (!text) return
                            const role = msg.role === 'user' ? 'user' : 'assistant'
                            const msgId = msg.id || `${role}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
                            const timestamp = msg.timestamp || Date.now()
                            setChatHistory((prev) => {
                                const existingIdx = prev.findIndex((item) => item.id === msgId)
                                if (existingIdx !== -1) {
                                    const next = [...prev]
                                    next[existingIdx] = { ...next[existingIdx], role, text }
                                    return next
                                }
                                return [...prev, { id: msgId, role, text, timestamp }]
                            })
                        }
                    } catch {}
                })

                const publishLang = () => {
                    try {
                        const langPayload = new TextEncoder().encode(
                            JSON.stringify({ type: 'stt_language', language: sttLangRef.current })
                        )
                        room.localParticipant.publishData(langPayload, { reliable: true, topic: 'avatar' }).catch(() => {})
                    } catch {}
                }

                room.on(RoomEvent.ParticipantConnected, publishLang)
                await room.connect(lkUrl, token)
                await room.localParticipant.setMicrophoneEnabled(true)
                publishLang()

                if (!cancelled) {
                    setStatus('connected')
                    timerRef.current = setInterval(() => setElapsed((e) => e + 1), 1000)
                }
            } catch (err) {
                console.error('[AURA] Call connection error:', err)
                if (!cancelled) setStatus('error')
            }
        }

        const handleUnload = () => { roomRef.current?.disconnect() }
        window.addEventListener('beforeunload', handleUnload)
        connect()
        return () => {
            cancelled = true
            window.removeEventListener('beforeunload', handleUnload)
            cleanup()
        }
    }, [conversationId, cleanup])

    const handleHangup = () => { cleanup(); onClose() }

    const toggleMute = useCallback(async () => {
        const room = roomRef.current
        if (!room) return
        const newMuted = !muted
        await room.localParticipant.setMicrophoneEnabled(!newMuted)
        setMuted(newMuted)
    }, [muted])

    const handleSttLangChange = useCallback(async (nextLang) => {
        setSttLang(nextLang)
        sttLangRef.current = nextLang
        try { localStorage.setItem('aura_stt_language', nextLang) } catch {}
        const room = roomRef.current
        if (!room?.localParticipant) return
        try {
            const payload = new TextEncoder().encode(JSON.stringify({ type: 'stt_language', language: nextLang }))
            await room.localParticipant.publishData(payload, { reliable: true, topic: 'avatar' })
        } catch (err) {
            console.warn('[AURA] Failed to publish STT language:', err)
        }
    }, [])

    const triggerDebugExpression = useCallback((key, duration = 8.0) => {
        if (cycleTimerRef.current) { clearInterval(cycleTimerRef.current); cycleTimerRef.current = null; setCycling(false) }
        if (cueTimerRef.current) { clearTimeout(cueTimerRef.current); cueTimerRef.current = null }
        setActiveDebugExpr(key)
        if (key === 'neutral') {
            setActiveCueExpr(null)
            avatarRef.current?.resetNeutral()
        } else {
            setActiveCueExpr(key)
            avatarRef.current?.setExpression([key], duration)
            cueTimerRef.current = setTimeout(() => setActiveCueExpr(null), duration * 1000)
        }
    }, [])

    const toggleDebugCycle = useCallback(() => {
        if (cycleTimerRef.current) { clearInterval(cycleTimerRef.current); cycleTimerRef.current = null; setCycling(false); return }
        setCycling(true)
        let idx = 0
        const fire = () => {
            const item = DEBUG_EXPRESSIONS[idx % DEBUG_EXPRESSIONS.length]
            setActiveDebugExpr(item.key)
            setActiveCueExpr(item.key)
            avatarRef.current?.setExpression([item.key], 2.0)
            idx += 1
        }
        fire()
        cycleTimerRef.current = setInterval(fire, 1800)
    }, [])

    const handleDebugState = useCallback((nextState) => {
        setDebugState(nextState)
        avatarRef.current?.setSearching(nextState === 'searching')
        avatarRef.current?.setSpeaking(nextState === 'speaking')
    }, [])

    const handleDebugMouth = useCallback((val) => {
        setDebugMouth(val)
        avatarRef.current?.setMouthOpen(val)
    }, [])

    const formatTime = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`

    return (
        <div className="fixed inset-0 z-50 bg-white/95 backdrop-blur-xl animate-in fade-in duration-500">
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none opacity-[0.03]">
                <h1 className="text-[20vw] font-black tracking-tighter">PROJECT AURA</h1>
            </div>

            <div className="absolute inset-0 flex items-center justify-center">
                <AvatarRenderer ref={avatarRef} width={viewport.width} height={viewport.height} />
            </div>

            <AvatarCues
                isSearching={voiceActivity === 'searching' || debugState === 'searching'}
                searchLabel={voiceStatusMsg}
                activeExpr={activeCueExpr}
            />

            <ExpressionDebugDrawer
                open={debugOpen}
                onToggleOpen={() => setDebugOpen((o) => !o)}
                activeExpr={activeDebugExpr}
                cycling={cycling}
                avatarState={debugState}
                mouthOpen={debugMouth}
                onSelectExpr={triggerDebugExpression}
                onToggleCycle={toggleDebugCycle}
                onSelectState={handleDebugState}
                onMouthChange={handleDebugMouth}
            />

            {/* STT Language Switcher */}
            <div className="absolute top-6 right-6 z-10 flex items-center gap-1.5 px-2 py-1.5 rounded-full bg-white/90 border border-slate-200 shadow-sm backdrop-blur-md">
                <span className="material-icons-round text-sm text-slate-400 pl-1.5" title="Voice Input Language (STT)">
                    translate
                </span>
                {STT_LANG_OPTIONS.map((opt) => (
                    <button
                        key={opt.value}
                        type="button"
                        onClick={() => handleSttLangChange(opt.value)}
                        title={opt.title}
                        className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all cursor-pointer ${
                            sttLang === opt.value
                                ? 'bg-[#f97316] text-white shadow-sm'
                                : 'text-slate-500 hover:text-slate-900 hover:bg-slate-100'
                        }`}
                    >
                        {opt.label}
                    </button>
                ))}
            </div>

            {/* Voice Chat History */}
            <div className="absolute bottom-6 right-6 z-20 flex flex-col items-end">
                {chatOpen ? (
                    <div
                        className="w-80 sm:w-[340px] max-w-[calc(100vw-3rem)] h-[min(400px,48vh)] rounded-2xl bg-white/90 border border-slate-200 shadow-xl backdrop-blur-md flex flex-col overflow-hidden"
                        aria-label="Chat History"
                    >
                        <div className="flex items-center justify-between px-3.5 py-2.5 border-b border-slate-200/80 bg-white/70 shrink-0">
                            <div className="flex items-center gap-2 min-w-0">
                                <span className="material-icons-round text-base text-[#f97316]">chat</span>
                                <span className="text-xs font-bold text-slate-800 tracking-tight truncate">
                                    Chat History
                                </span>
                                {chatHistory.length > 0 && (
                                    <span className="px-1.5 py-0.5 rounded-full bg-orange-100 text-[#ea580c] text-[10px] font-bold tabular-nums">
                                        {chatHistory.length}
                                    </span>
                                )}
                            </div>
                            <button
                                type="button"
                                onClick={() => setChatOpen(false)}
                                aria-label="Minimize chat history"
                                title="Minimize chat history"
                                className="p-1 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
                            >
                                <span className="material-icons-round text-base">expand_more</span>
                            </button>
                        </div>

                        <div
                            role="log"
                            aria-live="polite"
                            className="flex-1 overflow-y-auto px-3.5 py-3 space-y-2.5"
                        >
                            {chatHistory.length === 0 ? (
                                <div className="h-full flex items-center justify-center text-center px-4">
                                    <p className="text-xs text-slate-400 leading-relaxed">
                                        Mulai berbicara — riwayat percakapan akan muncul di sini.
                                    </p>
                                </div>
                            ) : (
                                chatHistory.map((item) => {
                                    const isUser = item.role === 'user'
                                    return (
                                        <div
                                            key={item.id}
                                            className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                                        >
                                            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-0.5 px-1">
                                                {isUser ? 'User' : 'AURA'}
                                            </span>
                                            <div
                                                className={`max-w-[88%] rounded-2xl px-3 py-2 text-xs leading-relaxed break-words whitespace-pre-wrap ${
                                                    isUser
                                                        ? 'bg-[#f97316] text-white rounded-br-sm shadow-sm'
                                                        : 'bg-slate-100 text-slate-800 border border-slate-200/80 rounded-bl-sm'
                                                }`}
                                            >
                                                {item.text}
                                            </div>
                                        </div>
                                    )
                                })
                            )}
                            <div ref={chatEndRef} />
                        </div>
                    </div>
                ) : (
                    <button
                        type="button"
                        onClick={() => setChatOpen(true)}
                        aria-label="Open chat history"
                        title="Open chat history"
                        className="inline-flex items-center gap-2 px-3.5 py-2 rounded-full bg-white/90 border border-slate-200 shadow-lg backdrop-blur-md text-xs font-bold text-slate-700 hover:text-slate-900 hover:border-slate-300 transition-all cursor-pointer"
                    >
                        <span className="material-icons-round text-base text-[#f97316]">chat</span>
                        <span>Chat History</span>
                        {chatHistory.length > 0 && (
                            <span className="px-1.5 py-0.5 rounded-full bg-orange-100 text-[#ea580c] text-[10px] font-bold tabular-nums">
                                {chatHistory.length}
                            </span>
                        )}
                        <span className="material-icons-round text-base text-slate-400">expand_less</span>
                    </button>
                )}
            </div>

            {/* Bottom Controls */}
            <div className="absolute bottom-12 left-1/2 -translate-x-1/2 flex flex-col items-center gap-6 w-full max-w-md px-6">
                {status === 'connected' && voiceStatusMsg && (
                    <div className="inline-flex items-center gap-2.5 px-4 py-2 rounded-full bg-white/95 border border-orange-200 shadow-lg shadow-orange-500/10 text-xs font-semibold text-slate-700 max-w-full animate-in fade-in slide-in-from-bottom-2 duration-200">
                        <span className={`material-icons-round text-base text-primary shrink-0 ${voiceActivity === 'loading_voice' ? 'animate-spin' : 'animate-pulse'}`}>
                            {voiceActivity === 'loading_voice' ? 'autorenew' : 'travel_explore'}
                        </span>
                        <span className="truncate">{voiceStatusMsg}</span>
                    </div>
                )}

                <div className="text-center">
                    <h2 className="text-slate-900 text-3xl font-black tracking-tight mb-1 uppercase">Project AURA</h2>
                    <p className="text-primary font-black tracking-[0.3em] text-[10px] uppercase tabular-nums">
                        {status === 'connecting' && 'Establishing Connection...'}
                        {status === 'connected' && (
                            voiceActivity === 'searching'
                                ? `Researching — ${formatTime(elapsed)}`
                                : voiceActivity === 'loading_voice'
                                    ? 'Preparing Voice Engine...'
                                    : `Live Interaction — ${formatTime(elapsed)}`
                        )}
                        {status === 'error' && 'Voice Connection Failed'}
                    </p>
                </div>

                <div className="flex items-center gap-6">
                    {status === 'connected' && (
                        <div className="flex items-end gap-1.5 h-12">
                            {[38, 65, 90, 50, 75, 100, 60, 85, 45, 70, 55, 35].map((h, i) => (
                                <div
                                    key={i}
                                    className="w-1.5 bg-primary/25 rounded-full animate-bounce"
                                    style={{ height: `${h}%`, animationDuration: `${0.6 + (i % 4) * 0.18}s` }}
                                />
                            ))}
                        </div>
                    )}

                    <button
                        type="button"
                        onClick={handleHangup}
                        aria-label="Close voice overlay"
                        className="w-20 h-20 rounded-full bg-slate-900 hover:bg-red-600 flex items-center justify-center text-white shadow-2xl transition-all duration-300 hover:scale-110 active:scale-95 group cursor-pointer"
                    >
                        <span className="material-icons-round text-4xl group-hover:rotate-90 transition-transform">close</span>
                    </button>

                    <button
                        type="button"
                        onClick={toggleMute}
                        aria-label={muted ? 'Unmute microphone' : 'Mute microphone'}
                        className={`w-12 h-12 rounded-full border flex items-center justify-center transition-all duration-300 cursor-pointer ${
                            muted
                                ? 'bg-red-500 border-red-500 text-white hover:bg-red-600'
                                : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100 hover:border-slate-300'
                        }`}
                        title={muted ? 'Unmute microphone' : 'Mute microphone'}
                    >
                        <span className="material-icons-round">{muted ? 'mic_off' : 'mic'}</span>
                    </button>
                </div>
            </div>
        </div>
    )
}
