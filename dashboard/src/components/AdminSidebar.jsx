import { useNavigate, useLocation } from 'react-router-dom'
import { getOrCreateIdentity, getUserInitial } from '../lib/user'

const NAV_ITEMS = [
    { icon: 'chat_bubble_outline', label: 'Chat', path: '/' },
    { icon: 'tune', label: 'Control', path: '/admin' },
]

export default function AdminSidebar() {
    const navigate = useNavigate()
    const location = useLocation()
    const identity = getOrCreateIdentity()

    return (
        <aside className="w-20 lg:w-24 bg-white border-r border-slate-200 flex flex-col items-center py-8 gap-10">
            <button
                type="button"
                onClick={() => navigate('/')}
                title="Kembali ke Chat AURA"
                className="p-2 aura-gradient rounded-xl mb-2 shadow-lg shadow-primary/20 cursor-pointer hover:scale-105 transition-transform"
            >
                <span className="material-icons-round text-white text-3xl">blur_on</span>
            </button>

            <nav className="flex flex-col gap-6 flex-1">
                {NAV_ITEMS.map((item) => {
                    const isActive = item.path === location.pathname
                    return (
                        <button
                            key={item.label}
                            type="button"
                            onClick={() => navigate(item.path)}
                            className={`flex flex-col items-center gap-1 transition-colors cursor-pointer ${isActive ? 'text-primary' : 'text-slate-400 hover:text-primary'}`}
                        >
                            <div className="relative">
                                <span className="material-icons-round text-2xl">{item.icon}</span>
                                {isActive && (
                                    <div className="absolute -right-1 -top-1 w-2 h-2 bg-primary rounded-full" />
                                )}
                            </div>
                            <span className="text-[10px] font-semibold uppercase tracking-wider">{item.label}</span>
                        </button>
                    )
                })}
            </nav>

            <div className="mt-auto" title={`Profil aktif: ${identity}`}>
                <div className="w-10 h-10 rounded-full aura-gradient flex items-center justify-center text-white font-bold text-sm">
                    {getUserInitial(identity)}
                </div>
            </div>
        </aside>
    )
}
