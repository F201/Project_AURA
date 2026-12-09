import { useState } from 'react'
import { getOrCreateIdentity, setIdentity, getUserInitial } from '../lib/user'

export default function Sidebar({ conversations = [], activeId, onSelect, onNewChat, onDelete, onClose }) {
    const grouped = groupByDate(conversations)
    const [identity, setIdentityState] = useState(() => getOrCreateIdentity())
    const [editingUser, setEditingUser] = useState(false)
    const [draftName, setDraftName] = useState(identity)

    const saveIdentity = (e) => {
        e.preventDefault()
        const saved = setIdentity(draftName)
        setIdentityState(saved)
        setDraftName(saved)
        setEditingUser(false)
    }

    return (
        <aside className="w-full h-full flex flex-col bg-transparent">
            {/* Header */}
            <div className="p-5">
                <div className="flex items-center justify-between gap-2 mb-5">
                    <div className="flex items-center gap-3 min-w-0">
                        <div className="w-9 h-9 rounded-full aura-gradient flex items-center justify-center text-white shadow-lg shadow-primary/20 shrink-0">
                            <span className="material-icons-round text-sm">wb_sunny</span>
                        </div>
                        <div className="min-w-0">
                            <span className="font-bold text-base tracking-tight text-white/95 block leading-none truncate">Project AURA</span>
                            <span className="text-[10px] font-semibold uppercase tracking-widest text-primary/80">ASE Laboratory</span>
                        </div>
                    </div>
                    {onClose && (
                        <button
                            type="button"
                            onClick={onClose}
                            aria-label="Tutup sidebar"
                            title="Tutup sidebar (Ctrl+B)"
                            className="w-8 h-8 flex items-center justify-center rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer shrink-0"
                        >
                            <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <rect x="3" y="3" width="18" height="18" rx="2" />
                                <line x1="9" y1="3" x2="9" y2="21" />
                                <polyline points="15 9 12 12 15 15" />
                            </svg>
                        </button>
                    )}
                </div>

                <button
                    type="button"
                    onClick={onNewChat}
                    className="w-full py-3 px-4 bg-primary hover:bg-primary/90 text-white rounded-xl flex items-center justify-center gap-2 text-sm font-bold transition-all shadow-lg shadow-primary/20 group cursor-pointer"
                >
                    <span className="material-icons-round text-lg group-hover:rotate-90 transition-transform">add</span>
                    Obrolan Baru
                </button>
            </div>

            {/* Conversation list */}
            <div className="flex-1 overflow-y-auto custom-scrollbar-dark px-4 space-y-6">
                {Object.entries(grouped).map(([label, convos]) => (
                    <div key={label}>
                        <h3 className="px-3 mb-2.5 text-[10px] font-bold uppercase tracking-[0.18em] text-white/30">{label}</h3>
                        <div className="space-y-1">
                            {convos.map((c) => (
                                <div
                                    key={c.id}
                                    className={`w-full group flex items-center gap-2 px-3 py-2.5 rounded-xl transition-all border ${c.id === activeId
                                        ? 'bg-white/10 text-white border-white/10'
                                        : 'hover:bg-white/[0.04] text-slate-400 border-transparent hover:border-white/5'
                                        }`}
                                >
                                    <button
                                        type="button"
                                        onClick={() => onSelect(c.id)}
                                        className="flex-1 min-w-0 flex items-center gap-2.5 text-left cursor-pointer"
                                    >
                                        <span className={`material-icons-round text-sm shrink-0 ${c.id === activeId ? 'text-primary' : 'text-slate-500'}`}>
                                            {c.id === activeId ? 'auto_awesome' : 'chat_bubble_outline'}
                                        </span>
                                        <span className={`text-[13px] font-medium truncate ${c.id === activeId ? 'text-white' : ''}`}>
                                            {c.title}
                                        </span>
                                    </button>
                                    {onDelete && (
                                        <button
                                            type="button"
                                            onClick={(e) => {
                                                e.stopPropagation()
                                                onDelete(c.id)
                                            }}
                                            title="Hapus percakapan"
                                            className="opacity-0 group-hover:opacity-100 text-slate-500 hover:text-red-400 p-1 rounded-lg transition-all cursor-pointer shrink-0"
                                        >
                                            <span className="material-icons-round text-sm">delete_outline</span>
                                        </button>
                                    )}
                                </div>
                            ))}
                        </div>
                    </div>
                ))}

                {conversations.length === 0 && (
                    <div className="flex flex-col items-center justify-center py-10 text-white/25">
                        <span className="material-icons-round text-3xl mb-2">forum</span>
                        <p className="text-xs font-medium">Belum ada riwayat chat</p>
                    </div>
                )}
            </div>

            {/* Real Editable User Identity Footer */}
            <div className="p-4 mt-auto border-t border-white/5 bg-slate-950/30">
                {editingUser ? (
                    <form onSubmit={saveIdentity} className="flex items-center gap-2">
                        <input
                            type="text"
                            value={draftName}
                            onChange={(e) => setDraftName(e.target.value)}
                            placeholder="Nama / ID peneliti..."
                            autoFocus
                            className="flex-1 min-w-0 bg-slate-800 border border-white/15 rounded-lg px-2.5 py-1.5 text-xs text-white outline-none focus:border-primary"
                        />
                        <button
                            type="submit"
                            className="px-2.5 py-1.5 rounded-lg bg-primary text-white text-xs font-bold cursor-pointer"
                        >
                            OK
                        </button>
                    </form>
                ) : (
                    <button
                        type="button"
                        onClick={() => {
                            setDraftName(identity)
                            setEditingUser(true)
                        }}
                        title="Klik untuk ganti profil memori pengguna"
                        className="w-full flex items-center gap-3 p-2.5 rounded-xl hover:bg-white/[0.05] transition-all text-left cursor-pointer"
                    >
                        <div className="w-9 h-9 rounded-full aura-gradient flex items-center justify-center text-white font-bold text-sm shrink-0">
                            {getUserInitial(identity)}
                        </div>
                        <div className="flex-1 min-w-0">
                            <span className="text-[13px] font-semibold text-white truncate block">{identity}</span>
                            <span className="text-[10px] text-slate-400 block">Profil Memori Aktif • Edit</span>
                        </div>
                        <span className="material-icons-round text-slate-500 text-sm">edit</span>
                    </button>
                )}
            </div>
        </aside>
    )
}

function groupByDate(conversations) {
    const groups = {}
    const now = new Date()
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
    const yesterday = new Date(today.getTime() - 86400000)

    for (const c of conversations) {
        const d = new Date(c.updated_at || c.created_at)
        let label
        if (d >= today) label = 'Hari Ini'
        else if (d >= yesterday) label = 'Kemarin'
        else label = 'Sebelumnya'

        if (!groups[label]) groups[label] = []
        groups[label].push(c)
    }
    return groups
}
