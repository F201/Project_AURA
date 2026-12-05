export default function ChatHeader({
    onCallStart,
    isCallActive,
    onTuningOpen,
    isSidebarOpen = true,
    onOpenSidebar,
    onNewChat,
    activeTitle,
}) {
    return (
        <header className="flex items-center justify-between px-6 py-3.5 border-b border-slate-200/70 bg-white/90 backdrop-blur-md">
            <div className="flex items-center gap-3 min-w-0">
                {!isSidebarOpen && (
                    <div className="flex items-center gap-1.5 shrink-0">
                        <button
                            type="button"
                            onClick={onOpenSidebar}
                            aria-label="Buka sidebar"
                            title="Buka sidebar (Ctrl+B)"
                            className="w-9 h-9 flex items-center justify-center rounded-xl bg-slate-50 hover:bg-slate-100 text-slate-600 hover:text-slate-900 border border-slate-200 transition-colors cursor-pointer"
                        >
                            <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <rect x="3" y="3" width="18" height="18" rx="2" />
                                <line x1="9" y1="3" x2="9" y2="21" />
                                <polyline points="13 9 16 12 13 15" />
                            </svg>
                        </button>
                        {onNewChat && (
                            <button
                                type="button"
                                onClick={onNewChat}
                                aria-label="Obrolan baru"
                                title="Obrolan baru"
                                className="w-9 h-9 flex items-center justify-center rounded-xl bg-slate-50 hover:bg-slate-100 text-slate-600 hover:text-primary border border-slate-200 transition-colors cursor-pointer"
                            >
                                <span className="material-icons-round text-xl">add</span>
                            </button>
                        )}
                    </div>
                )}

                {!isSidebarOpen ? (
                    <div className="flex items-center gap-2.5 min-w-0">
                        <div className="w-8 h-8 rounded-full aura-gradient flex items-center justify-center text-white shrink-0">
                            <span className="material-icons-round text-base">auto_awesome</span>
                        </div>
                        <div className="min-w-0 hidden sm:block">
                            <h2 className="font-bold text-sm tracking-tight text-slate-900 leading-tight truncate">
                                {activeTitle || 'Project AURA'}
                            </h2>
                            <p className="text-[11px] text-slate-500 font-medium truncate">
                                ASE Lab • Bahasa Indonesia
                            </p>
                        </div>
                    </div>
                ) : (
                    <div className="min-w-0">
                        <h2 className="font-semibold text-sm text-slate-800 truncate">
                            {activeTitle || 'Obrolan Baru'}
                        </h2>
                        <p className="text-[11px] text-slate-500 font-medium truncate">
                            {isCallActive ? 'Sesi Suara Aktif' : 'Asisten Riset ASE Lab • Bahasa Indonesia'}
                        </p>
                    </div>
                )}
            </div>

            <div className="flex items-center gap-2.5 shrink-0">
                <button
                    type="button"
                    onClick={onCallStart}
                    className={`flex items-center gap-2 px-4 py-2 rounded-full text-xs font-semibold transition-colors cursor-pointer ${isCallActive
                        ? 'bg-primary text-white shadow-sm'
                        : 'bg-slate-50 hover:bg-slate-100 text-slate-700 border border-slate-200'
                        }`}
                >
                    <span className={`material-icons-round text-base ${isCallActive ? 'animate-pulse' : 'text-primary'}`}>
                        {isCallActive ? 'record_voice_over' : 'mic'}
                    </span>
                    <span>{isCallActive ? 'Live Voice Aktif' : 'Voice + Avatar'}</span>
                </button>

                <button
                    type="button"
                    onClick={onTuningOpen}
                    aria-label="Control Center"
                    className="w-9 h-9 flex items-center justify-center bg-slate-50 hover:bg-slate-100 text-slate-500 hover:text-primary rounded-xl border border-slate-200 transition-colors cursor-pointer"
                    title="Control Center (Memori, Model & API Keys)"
                >
                    <span className="material-icons-round text-lg">tune</span>
                </button>
            </div>
        </header>
    )
}
