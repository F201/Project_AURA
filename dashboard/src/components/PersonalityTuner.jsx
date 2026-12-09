import { useState, useEffect } from 'react'
import { apiFetch } from '../lib/api'

const PROVIDERS = [
    { value: 'openrouter', label: 'OpenRouter', hint: 'Routes to any model (DeepSeek, GPT, Gemini…)' },
    { value: 'openai', label: 'OpenAI', hint: 'Direct GPT access' },
    { value: 'groq', label: 'Groq', hint: 'Ultra-fast Llama / Mixtral inference' },
    { value: 'ollama', label: 'Ollama (local)', hint: 'Local models via Ollama' },
]

const MODEL_SUGGESTIONS = {
    openrouter: ['deepseek/deepseek-v4.1-flash-1017', 'deepseek/deepseek-v3.2', 'openai/gpt-4o-mini', 'google/gemini-2.5-flash'],
    openai: ['gpt-4o', 'gpt-4o-mini'],
    groq: ['llama-3.3-70b-versatile', 'llama-3.1-8b-instant'],
    ollama: ['llama3.2', 'qwen2.5', 'gemma2'],
}

export default function PersonalityTuner() {
    const [settings, setSettings] = useState({
        provider: 'openrouter',
        model: 'deepseek/deepseek-v4.1-flash-1017',
        temperature: 0.7,
        language: 'id',
        system_prompt: '',
    })
    const [saveState, setSaveState] = useState('idle')
    const [loaded, setLoaded] = useState(false)

    useEffect(() => {
        apiFetch('/settings')
            .then(data => {
                if (data) setSettings(prev => ({ ...prev, ...data }))
                setLoaded(true)
            })
            .catch(err => {
                console.error('Failed to load personality settings:', err)
                setLoaded(true)
            })
    }, [])

    const handleChange = (updates) => {
        setSettings(prev => ({ ...prev, ...updates }))
    }

    const saveSettings = async () => {
        setSaveState('saving')
        try {
            const payload = {
                system_prompt: settings.system_prompt,
                provider: settings.provider,
                model: settings.model,
                temperature: settings.temperature,
                language: settings.language,
            }
            await apiFetch('/settings', {
                method: 'PUT',
                body: JSON.stringify(payload),
            })
            setSaveState('saved')
            setTimeout(() => setSaveState('idle'), 2500)
        } catch (err) {
            console.error('Failed to save personality settings:', err)
            setSaveState('error')
            setTimeout(() => setSaveState('idle'), 3000)
        }
    }

    const btn = {
        idle: { label: 'Save Settings', icon: 'settings', cls: 'bg-[#f97316] hover:bg-[#ea580c] shadow-orange-500/20' },
        saving: { label: 'Saving...', icon: 'hourglass_top', cls: 'bg-orange-400 cursor-not-allowed' },
        saved: { label: 'Saved!', icon: 'check_circle', cls: 'bg-emerald-500 shadow-emerald-200' },
        error: { label: 'Failed', icon: 'error', cls: 'bg-red-500 shadow-red-200' },
    }[saveState]

    if (!loaded) return <TunerSkeleton />

    const provider = settings.provider || 'openrouter'
    const suggestions = MODEL_SUGGESTIONS[provider] || []

    return (
        <div className="bg-white p-8 rounded-xl border border-slate-200 shadow-sm flex flex-col gap-8">
            <div className="flex items-center justify-between">
                <h3 className="text-xl font-bold flex items-center gap-2">
                    <span className="material-icons-round text-[#f97316]">psychology</span>
                    Personality Engine
                </h3>
                <button
                    onClick={saveSettings}
                    disabled={saveState === 'saving' || !loaded}
                    className={`${btn.cls} text-white px-5 py-2 rounded-full text-sm font-bold transition-all shadow-lg flex items-center gap-2 cursor-pointer`}
                >
                    <span className="material-icons-round text-sm">{btn.icon}</span>
                    {btn.label}
                </button>
            </div>

            {/* Default Language */}
            <div className="space-y-3">
                <label className="block text-[10px] font-black text-slate-400 uppercase tracking-[0.2em]">
                    DEFAULT LANGUAGE
                </label>
                <div className="flex gap-2">
                    {[
                        { value: 'id', label: 'Bahasa Indonesia (Default)' },
                        { value: 'en', label: 'English' },
                    ].map(lang => (
                        <button
                            key={lang.value}
                            type="button"
                            onClick={() => handleChange({ language: lang.value })}
                            className={`px-4 py-2 rounded-xl text-xs font-bold border transition-all cursor-pointer ${(settings.language || 'id') === lang.value
                                ? 'bg-[#f97316] text-white border-[#f97316]'
                                : 'bg-white text-slate-500 border-slate-200 hover:border-orange-500/30'
                                }`}
                        >
                            {lang.label}
                        </button>
                    ))}
                </div>
            </div>

            {/* Provider picker */}
            <div className="space-y-4">
                <label className="block text-[10px] font-black text-slate-400 uppercase tracking-[0.2em]">
                    LLM PROVIDER
                </label>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {PROVIDERS.map(p => (
                        <button key={p.value} type="button" onClick={() => handleChange({ provider: p.value })} title={p.hint}
                            className={`px-4 py-3 rounded-2xl text-xs font-bold border transition-all text-left group cursor-pointer ${provider === p.value
                                ? 'bg-[#f97316] text-white border-[#f97316] shadow-lg shadow-orange-500/20'
                                : 'bg-white text-slate-500 border-slate-200 hover:border-orange-500/30 hover:text-[#f97316]'
                                }`}>
                            <div className="flex flex-col gap-0.5">
                                <span>{p.label}</span>
                                <span className={`text-[9px] font-medium opacity-50 ${provider === p.value ? 'text-white' : ''} truncate`}>
                                    {p.hint.split('(')[0]}
                                </span>
                            </div>
                        </button>
                    ))}
                </div>
            </div>

            {/* Model selection */}
            <div className="space-y-4">
                <label className="block text-[10px] font-black text-slate-400 uppercase tracking-[0.2em]">
                    MODEL ARCHITECTURE
                </label>
                <div className="relative group">
                    <input
                        type="text"
                        value={settings.model || ''}
                        onChange={e => handleChange({ model: e.target.value })}
                        placeholder="e.g. deepseek/deepseek-v4-flash"
                        list="model-suggestions"
                        className="w-full bg-white border border-slate-200 rounded-2xl px-5 py-4 text-sm font-mono text-slate-800 placeholder-slate-300 focus:border-[#f97316] focus:ring-4 focus:ring-orange-500/10 outline-none transition-all"
                    />
                    <div className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-300 group-focus-within:text-[#f97316] transition-all">
                        <span className="material-icons-round text-sm">precision_manufacturing</span>
                    </div>
                </div>
                <datalist id="model-suggestions">
                    {suggestions.map(m => <option key={m} value={m} />)}
                </datalist>
                {suggestions.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-1">
                        {suggestions.map(m => (
                            <button key={m} type="button" onClick={() => handleChange({ model: m })}
                                className="text-[10px] px-3 py-1.5 rounded-full bg-slate-100 text-slate-500 hover:bg-orange-500/10 hover:text-[#f97316] transition-all font-bold border border-transparent cursor-pointer">
                                {m.split('/').pop()}
                            </button>
                        ))}
                    </div>
                )}
            </div>

            {/* Hyperparameters */}
            <div className="space-y-4">
                <div className="flex justify-between items-center">
                    <label className="text-[10px] font-black text-slate-400 uppercase tracking-[0.2em]">Creativity (Temperature)</label>
                    <span className="text-[#f97316] font-mono text-xs font-bold px-2 py-0.5 bg-orange-500/10 rounded">{settings.temperature ?? 0.7}</span>
                </div>
                <input type="range" min="0" max="1" step="0.05"
                    value={settings.temperature ?? 0.7}
                    onChange={e => handleChange({ temperature: parseFloat(e.target.value) })}
                    className="w-full h-1.5 bg-slate-200 rounded-full appearance-none cursor-pointer accent-[#f97316]"
                />
            </div>

            <div>
                <label className="block text-sm font-bold text-slate-500 uppercase tracking-widest mb-3">
                    System Prompt Override
                </label>
                <div className="relative group">
                    <textarea
                        value={settings.system_prompt || ''}
                        onChange={e => handleChange({ system_prompt: e.target.value })}
                        placeholder="Biarkan kosong untuk memakai persona default AURA ASE Lab (Bahasa Indonesia)..."
                        className="w-full h-40 bg-white border border-slate-200 rounded-2xl p-5 font-mono text-sm text-slate-800 placeholder-slate-300 focus:border-[#f97316] outline-none transition-all focus:ring-4 focus:ring-orange-500/10 resize-none custom-scrollbar"
                    />
                </div>
            </div>
        </div>
    )
}

function TunerSkeleton() {
    return (
        <div className="bg-white p-8 rounded-xl border border-slate-200 shadow-sm animate-pulse">
            <div className="h-7 w-48 bg-slate-200 rounded mb-8" />
            <div className="space-y-8">
                {[1, 2, 3].map((i) => (
                    <div key={i} className="space-y-3">
                        <div className="h-4 w-24 bg-slate-200 rounded" />
                        <div className="h-2 w-full bg-slate-100 rounded-full" />
                    </div>
                ))}
            </div>
        </div>
    )
}
