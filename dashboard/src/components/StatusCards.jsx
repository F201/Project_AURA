import { useState, useEffect } from 'react'
import { apiFetch } from '../lib/api'

export default function StatusCards() {
    const [stats, setStats] = useState({
        backend: 'sqlite',
        memories: 0,
        messages: 0,
        conversations: 0,
    })

    useEffect(() => {
        apiFetch('/memory/stats')
            .then(data => {
                if (data) setStats(prev => ({ ...prev, ...data }))
            })
            .catch(err => console.error('[AURA] Failed to fetch stats:', err))
    }, [])

    const CARDS = [
        {
            label: 'Database',
            icon: 'storage',
            value: (stats.backend || 'sqlite').toUpperCase(),
            textColor: 'text-emerald-600',
            footer: 'Active storage backend',
        },
        {
            label: 'Chat Messages',
            icon: 'chat',
            value: stats.messages,
            unit: `across ${stats.conversations || 0} chats`,
            textColor: 'text-slate-800',
            footer: 'Saved conversation history',
        },
        {
            label: 'Saved Memories',
            icon: 'bookmark',
            value: stats.memories,
            unit: 'facts',
            textColor: 'text-primary',
            footer: 'User & research facts',
        },
    ]

    return (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {CARDS.map((card) => (
                <div key={card.label} className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-sm relative overflow-hidden">
                    <div className="flex items-center justify-between mb-3">
                        <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">{card.label}</span>
                        <span className="material-icons-round text-lg text-slate-300">{card.icon}</span>
                    </div>

                    <div className="flex items-baseline gap-2 mb-3">
                        <span className={`text-3xl font-black tracking-tight ${card.textColor}`}>
                            {card.value}
                        </span>
                        {card.unit && <span className="text-xs text-slate-400 font-semibold">{card.unit}</span>}
                    </div>

                    <p className="text-xs text-slate-400 font-medium pt-3 border-t border-slate-100">{card.footer}</p>
                </div>
            ))}
        </div>
    )
}
