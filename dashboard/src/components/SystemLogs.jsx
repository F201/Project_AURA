import { useState, useEffect, useRef } from 'react'
import { apiFetch } from '../lib/api'

const LEVEL_COLORS = {
    INFO: 'text-emerald-400',
    WARN: 'text-amber-400',
    ERROR: 'text-red-400',
    SYNC: 'text-primary',
}

export default function SystemLogs() {
    const [logs, setLogs] = useState([])
    const containerRef = useRef(null)

    useEffect(() => {
        const loadLogs = async () => {
            try {
                const data = await apiFetch('/memory/logs?limit=50')
                if (data?.logs) setLogs([...data.logs].reverse())
            } catch {
                // ignore polling error when backend is offline
            }
        }
        loadLogs()
        const timer = setInterval(loadLogs, 5000)
        return () => clearInterval(timer)
    }, [])

    useEffect(() => {
        if (containerRef.current) {
            containerRef.current.scrollTop = containerRef.current.scrollHeight
        }
    }, [logs])

    const formatTime = (ts) => {
        return new Date(ts).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' })
    }

    return (
        <div className="bg-slate-900 rounded-xl overflow-hidden border border-slate-800 shadow-2xl">
            <div className="bg-slate-800/50 px-6 py-3 border-b border-slate-800 flex justify-between items-center">
                <div className="flex items-center gap-2">
                    <span className="material-icons-round text-primary text-sm">terminal</span>
                    <span className="text-xs font-bold text-slate-400 tracking-widest uppercase">
                        System Logs — Research &amp; Memory Activity
                    </span>
                </div>
                <div className="flex gap-1.5">
                    <div className="w-2.5 h-2.5 rounded-full bg-slate-700" />
                    <div className="w-2.5 h-2.5 rounded-full bg-slate-700" />
                    <div className="w-2.5 h-2.5 rounded-full bg-primary/40" />
                </div>
            </div>

            <div ref={containerRef} className="p-6 h-64 overflow-y-auto font-mono text-sm space-y-2 custom-scrollbar">
                {logs.length === 0 && (
                    <p className="text-slate-500 text-center">No logs yet. Research tool calls and activity will appear here.</p>
                )}

                {logs.map((log) => (
                    <div key={log.id} className="flex gap-4">
                        <span className="text-primary/60 font-medium whitespace-nowrap">
                            [{formatTime(log.created_at)}]
                        </span>
                        <span className={LEVEL_COLORS[log.level] || 'text-slate-300'}>
                            {log.level}:
                        </span>
                        <span className="text-slate-300">{log.message}</span>
                    </div>
                ))}

                <div className="flex gap-4 animate-pulse">
                    <span className="text-primary font-bold">_</span>
                </div>
            </div>
        </div>
    )
}
