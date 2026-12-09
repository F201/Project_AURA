import { useState, useEffect, useCallback } from 'react'
import { apiFetch } from '../lib/api'
import { getOrCreateIdentity } from '../lib/user'

const CATEGORY_BADGES = {
    profile: 'bg-sky-50 text-sky-700 border-sky-200',
    research: 'bg-purple-50 text-purple-700 border-purple-200',
    project: 'bg-orange-50 text-orange-700 border-orange-200',
    preference: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    decision: 'bg-amber-50 text-amber-700 border-amber-200',
    general: 'bg-slate-100 text-slate-600 border-slate-200',
}

export default function MemoryInspector() {
    const [memories, setMemories] = useState([])
    const [query, setQuery] = useState('')
    const [newFact, setNewFact] = useState('')
    const [category, setCategory] = useState('research')
    const [loading, setLoading] = useState(true)

    const loadMemories = useCallback(async () => {
        setLoading(true)
        try {
            const data = query.trim()
                ? await apiFetch(`/memory/search?query=${encodeURIComponent(query.trim())}&limit=25`)
                : await apiFetch('/memory/list?limit=50')
            setMemories(data.results || data.memories || [])
        } catch (err) {
            console.error('[AURA] Failed to load memories:', err)
        } finally {
            setLoading(false)
        }
    }, [query])

    useEffect(() => {
        loadMemories()
    }, [loadMemories])

    const handleAdd = async (e) => {
        e.preventDefault()
        if (!newFact.trim()) return
        try {
            await apiFetch('/memory/facts', {
                method: 'POST',
                body: JSON.stringify({
                    identity: getOrCreateIdentity(),
                    fact: newFact.trim(),
                    category,
                    importance: 0.8,
                }),
            })
            setNewFact('')
            loadMemories()
        } catch (err) {
            console.error('[AURA] Failed to add fact:', err)
        }
    }

    const handleDelete = async (id) => {
        try {
            await apiFetch(`/memory/${id}`, { method: 'DELETE' })
            setMemories(prev => prev.filter(m => m.id !== id))
        } catch (err) {
            console.error('[AURA] Failed to delete memory:', err)
        }
    }

    return (
        <div className="bg-white p-8 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center justify-between mb-6">
                <h3 className="text-xl font-bold flex items-center gap-2">
                    <span className="material-icons-round text-primary">memory</span>
                    Memory Inspector
                </h3>
                <span className="text-xs font-bold text-slate-400 uppercase tracking-widest">
                    {memories.length} Stored Facts
                </span>
            </div>

            {/* Hybrid Search */}
            <div className="flex gap-2 mb-4">
                <input
                    type="text"
                    value={query}
                    onChange={e => setQuery(e.target.value)}
                    placeholder="Cari memori (hybrid FTS5 + semantic)..."
                    className="flex-1 bg-bg-light border border-slate-200 rounded-lg px-3 py-2 text-sm outline-none focus:border-primary"
                />
                {query && (
                    <button
                        type="button"
                        onClick={() => setQuery('')}
                        className="px-3 py-2 text-xs font-bold text-slate-500 hover:text-slate-800"
                    >
                        Reset
                    </button>
                )}
            </div>

            {/* Quick Add Fact */}
            <form onSubmit={handleAdd} className="flex flex-col sm:flex-row gap-2 mb-6">
                <select
                    value={category}
                    onChange={e => setCategory(e.target.value)}
                    className="bg-bg-light border border-slate-200 rounded-lg px-3 py-2 text-xs font-bold text-slate-600 outline-none"
                >
                    <option value="research">research</option>
                    <option value="profile">profile</option>
                    <option value="project">project</option>
                    <option value="preference">preference</option>
                    <option value="decision">decision</option>
                    <option value="general">general</option>
                </select>
                <input
                    type="text"
                    value={newFact}
                    onChange={e => setNewFact(e.target.value)}
                    placeholder="Tambah fakta memori baru untuk AURA..."
                    className="flex-1 bg-bg-light border border-slate-200 rounded-lg px-3 py-2 text-sm outline-none focus:border-primary"
                />
                <button
                    type="submit"
                    className="bg-primary hover:bg-primary/90 text-white px-4 py-2 rounded-lg text-xs font-bold cursor-pointer"
                >
                    Simpan
                </button>
            </form>

            {/* Memory List */}
            <div className="space-y-2.5 max-h-72 overflow-y-auto custom-scrollbar pr-1">
                {loading && <p className="text-xs text-slate-400">Loading memories...</p>}
                {!loading && memories.length === 0 && (
                    <p className="text-xs text-slate-400 text-center py-6">
                        Belum ada memori tersimpan. Mulai chat dengan AURA atau tambahkan fakta di atas.
                    </p>
                )}
                {memories.map(m => (
                    <div
                        key={m.id}
                        className="flex items-start justify-between gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100 hover:border-primary/20 transition-all"
                    >
                        <div className="min-w-0">
                            <div className="flex items-center gap-2 mb-1">
                                <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full border ${CATEGORY_BADGES[m.category] || CATEGORY_BADGES.general}`}>
                                    {m.category || 'general'}
                                </span>
                                <span className="text-[10px] text-slate-400 font-mono">
                                    imp: {Number(m.importance ?? 0.6).toFixed(1)}
                                </span>
                                {m.score !== undefined && (
                                    <span className="text-[10px] text-primary font-mono">
                                        score: {m.score}
                                    </span>
                                )}
                            </div>
                            <p className="text-sm text-slate-700 leading-snug">{m.content}</p>
                        </div>
                        <button
                            type="button"
                            onClick={() => handleDelete(m.id)}
                            className="text-slate-400 hover:text-red-500 p-1 cursor-pointer"
                            title="Delete memory"
                        >
                            <span className="material-icons-round text-base">delete_outline</span>
                        </button>
                    </div>
                ))}
            </div>
        </div>
    )
}
