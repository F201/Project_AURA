import { useState, useEffect } from 'react'
import { apiFetch } from '../lib/api'

const KEY_GROUPS = [
    {
        label: 'LLM Providers',
        icon: 'psychology',
        fields: [
            { key: 'openrouter_api_key', label: 'OpenRouter API Key (Default)', placeholder: 'sk-or-v1-...', hint: 'Routes to DeepSeek, GPT, Gemini, Mistral, and more' },
            { key: 'groq_api_key', label: 'Groq API Key', placeholder: 'gsk_...', hint: 'Optional: fast Llama / Mixtral inference' },
            { key: 'ollama_base_url', label: 'Ollama Base URL', placeholder: 'http://localhost:11434', hint: 'Optional: local LLMs via Ollama', isUrl: true },
        ],
    },
    {
        label: 'Research Tools (ASE Lab)',
        icon: 'science',
        fields: [
            { key: 'firecrawl_base_url', label: 'Firecrawl Base URL (Local / Self-Hosted)', placeholder: 'http://localhost:3002/v2', hint: 'Default local Firecrawl: http://localhost:3002/v2 (no key needed). Leave empty for Firecrawl Cloud.', isUrl: true },
            { key: 'firecrawl_api_key', label: 'Firecrawl API Key', placeholder: 'fc-...', hint: 'Required for Firecrawl Cloud; optional for self-hosted/local Firecrawl' },
            { key: 'semantic_scholar_api_key', label: 'Semantic Scholar API Key (Optional)', placeholder: 's2-...', hint: 'Optional for higher rate limits (arXiv & S2 work without a key)' },
        ],
    },
    {
        label: 'Voice (Optional Cloud Opt-in)',
        icon: 'mic',
        fields: [
            { key: 'deepgram_api_key', label: 'Deepgram API Key (STT opt-in)', placeholder: 'your_deepgram_key', hint: 'Default STT is local faster-whisper (Indonesian)' },
            { key: 'cartesia_api_key', label: 'Cartesia API Key (TTS opt-in)', placeholder: 'your_cartesia_key', hint: 'Default TTS is local Piper / Edge-TTS (Indonesian)', note: 'Requires agent restart' },
        ],
    },
    {
        label: 'LiveKit',
        icon: 'cell_tower',
        note: 'Requires agent restart',
        fields: [
            { key: 'livekit_url', label: 'LiveKit URL', placeholder: 'wss://your-project.livekit.cloud', isUrl: true },
            { key: 'livekit_api_key', label: 'LiveKit API Key', placeholder: 'API key' },
            { key: 'livekit_api_secret', label: 'LiveKit API Secret', placeholder: 'API secret' },
        ],
    },
]

export default function ApiKeys() {
    const [statusMap, setStatusMap] = useState({})
    const [draft, setDraft] = useState({})
    const [visible, setVisible] = useState({})
    const [saveState, setSaveState] = useState('idle')
    const [loaded, setLoaded] = useState(false)

    useEffect(() => {
        apiFetch('/settings/keys')
            .then(data => {
                if (data) setStatusMap(data)
                setLoaded(true)
            })
            .catch(err => {
                console.error('Failed to load API key status:', err)
                setLoaded(true)
            })
    }, [])

    const patch = (key, value) => setDraft(d => ({ ...d, [key]: value }))
    const toggleVisible = key => setVisible(v => ({ ...v, [key]: !v[key] }))

    const saveKeys = async () => {
        setSaveState('saving')
        try {
            const payload = Object.fromEntries(
                Object.entries(draft).filter(([, v]) => v !== undefined && String(v).trim() !== '')
            )
            if (Object.keys(payload).length > 0) {
                await apiFetch('/settings/keys', {
                    method: 'PUT',
                    body: JSON.stringify(payload),
                })
                const refreshed = await apiFetch('/settings/keys')
                setStatusMap(refreshed)
                setDraft({})
            }
            setSaveState('saved')
            setTimeout(() => setSaveState('idle'), 2500)
        } catch (err) {
            console.error('Failed to save API keys:', err)
            setSaveState('error')
            setTimeout(() => setSaveState('idle'), 3000)
        }
    }

    const btn = {
        idle: { label: 'Save API Keys', icon: 'key', cls: 'bg-primary hover:bg-primary/90 shadow-primary/20' },
        saving: { label: 'Saving...', icon: 'hourglass_top', cls: 'bg-primary/70 cursor-not-allowed' },
        saved: { label: 'Keys Saved!', icon: 'check_circle', cls: 'bg-emerald-500 shadow-emerald-200' },
        error: { label: 'Save Failed', icon: 'error', cls: 'bg-red-500 shadow-red-200' },
    }[saveState]

    return (
        <div className="bg-white p-8 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center justify-between mb-8">
                <h3 className="text-xl font-bold flex items-center gap-2">
                    <span className="material-icons-round text-primary">vpn_key</span>
                    API Keys
                </h3>
                <button
                    onClick={saveKeys}
                    disabled={saveState === 'saving' || !loaded}
                    className={`${btn.cls} text-white px-5 py-2 rounded-full text-sm font-bold transition-all shadow-lg flex items-center gap-2 cursor-pointer`}
                >
                    <span className="material-icons-round text-sm">{btn.icon}</span>
                    {btn.label}
                </button>
            </div>

            <div className="space-y-8">
                {KEY_GROUPS.map(({ label, icon, note, fields }) => (
                    <div key={label}>
                        <div className="flex items-center gap-2 mb-3">
                            <span className="material-icons-round text-base text-slate-400">{icon}</span>
                            <span className="text-xs font-bold text-slate-400 uppercase tracking-widest">{label}</span>
                            {note && (
                                <span className="ml-auto text-xs text-amber-500 font-medium flex items-center gap-1">
                                    <span className="material-icons-round text-xs">info</span>{note}
                                </span>
                            )}
                        </div>
                        <div className="space-y-3">
                            {fields.map(({ key, label: fl, placeholder, note: fn, hint, isUrl }) => {
                                const isSet = statusMap[key] === 'set'
                                return (
                                    <div key={key}>
                                        <div className="flex items-center justify-between mb-1">
                                            <label className="block text-sm font-medium text-slate-600">{fl}</label>
                                            {isSet && (
                                                <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-600 border border-emerald-200">
                                                    Configured
                                                </span>
                                            )}
                                        </div>
                                        {hint && <p className="text-xs text-slate-400 mb-1">{hint}</p>}
                                        <div className="relative">
                                            <input
                                                type={isUrl || visible[key] ? 'text' : 'password'}
                                                value={draft[key] ?? ''}
                                                onChange={e => patch(key, e.target.value)}
                                                placeholder={isSet ? '•••••••• (saved — enter new value to replace)' : placeholder}
                                                className="w-full bg-bg-light border border-slate-200 rounded-lg px-3 py-2 pr-10 text-sm font-mono focus:ring-1 focus:ring-primary focus:border-primary outline-none"
                                            />
                                            {!isUrl && (
                                                <button
                                                    type="button"
                                                    onClick={() => toggleVisible(key)}
                                                    className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                                                >
                                                    <span className="material-icons-round text-base">
                                                        {visible[key] ? 'visibility_off' : 'visibility'}
                                                    </span>
                                                </button>
                                            )}
                                        </div>
                                        {fn && (
                                            <p className="text-xs text-amber-500 mt-1 flex items-center gap-1">
                                                <span className="material-icons-round text-xs">info</span>{fn}
                                            </p>
                                        )}
                                    </div>
                                )
                            })}
                        </div>
                    </div>
                ))}
            </div>

            <p className="mt-6 text-xs text-slate-400 flex items-start gap-1.5">
                <span className="material-icons-round text-xs mt-0.5">lock</span>
                Stored locally in your SQLite database (or configured PostgreSQL/Supabase backend). Leave empty to keep existing or <code className="font-mono">.env</code> values.
            </p>
        </div>
    )
}
