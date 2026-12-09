import AdminSidebar from '../components/AdminSidebar'
import StatusCards from '../components/StatusCards'
import PersonalityTuner from '../components/PersonalityTuner'
import ApiKeys from '../components/ApiKeys'
import MemoryInspector from '../components/MemoryInspector'
import KnowledgeBase from '../components/KnowledgeBase'
import SystemLogs from '../components/SystemLogs'

export default function AdminPage() {
    return (
        <div className="flex h-screen overflow-hidden bg-bg-light text-slate-800 font-admin">
            <AdminSidebar />

            <main className="flex-1 p-6 lg:p-8 overflow-y-auto custom-scrollbar">
                <header className="mb-8 flex flex-wrap justify-between items-end gap-4">
                    <div>
                        <h1 className="text-3xl font-bold tracking-tight text-slate-900 mb-1">
                            Project AURA <span className="text-slate-400 font-normal">Control Center</span>
                        </h1>
                        <p className="text-sm text-slate-500">
                            ASE Lab • SQLite Local Storage • Indonesian Voice &amp; Research Agent
                        </p>
                    </div>
                    <div className="flex items-center gap-2 px-3.5 py-1.5 bg-white rounded-full border border-slate-200 text-xs font-semibold text-slate-700">
                        <div className="w-2 h-2 rounded-full bg-emerald-500" />
                        <span>Local AI Service</span>
                    </div>
                </header>

                <div className="mb-8">
                    <StatusCards />
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
                    <div className="flex flex-col gap-6">
                        <PersonalityTuner />
                        <MemoryInspector />
                    </div>

                    <div className="flex flex-col gap-6">
                        <ApiKeys />
                        <KnowledgeBase />
                    </div>
                </div>

                <SystemLogs />
            </main>
        </div>
    )
}
