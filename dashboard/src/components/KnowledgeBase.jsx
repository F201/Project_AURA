import { useState, useEffect } from 'react'
import { apiFetch } from '../lib/api'

export default function KnowledgeBase() {
    const [files, setFiles] = useState([])
    const [uploading, setUploading] = useState(false)

    useEffect(() => { loadFiles() }, [])

    const loadFiles = async () => {
        try {
            const data = await apiFetch('/rag/list')
            if (data?.documents) setFiles(data.documents)
        } catch (err) {
            console.error('[AURA] Failed to load documents:', err)
        }
    }

    const handleUpload = async (e) => {
        const file = e.target.files?.[0]
        if (!file) return

        setUploading(true)
        try {
            const formData = new FormData()
            formData.append('file', file)
            await apiFetch('/rag/upload', { method: 'POST', body: formData })
            setTimeout(loadFiles, 800)
        } catch (err) {
            console.error('[AURA] Upload failed:', err)
        } finally {
            setUploading(false)
            e.target.value = ''
        }
    }

    const handleDelete = async (source) => {
        try {
            await apiFetch(`/rag/${encodeURIComponent(source)}`, { method: 'DELETE' })
            setFiles(prev => prev.filter(f => f.source !== source))
        } catch (err) {
            console.error('[AURA] Delete failed:', err)
        }
    }

    return (
        <div className="bg-white p-8 rounded-xl border border-slate-200 shadow-sm flex flex-col">
            <div className="flex justify-between items-center mb-6">
                <h3 className="text-xl font-bold flex items-center gap-2">
                    <span className="material-icons-round text-primary">library_books</span>
                    Uploaded Documents
                </h3>
                <span className="text-xs font-bold text-slate-400 uppercase tracking-widest">
                    {files.length} Files
                </span>
            </div>

            <div className="space-y-2.5 mb-6 max-h-56 overflow-y-auto custom-scrollbar">
                {files.map((f) => (
                    <div key={f.source} className="flex items-center justify-between p-3 bg-slate-50 rounded-xl border border-slate-100">
                        <div>
                            <h4 className="text-sm font-bold text-slate-800">{f.source}</h4>
                            <p className="text-[11px] text-slate-400">{f.chunks} chunks indexed</p>
                        </div>
                        <button
                            type="button"
                            onClick={() => handleDelete(f.source)}
                            className="text-slate-400 hover:text-red-500 p-1 cursor-pointer"
                        >
                            <span className="material-icons-round text-lg">delete_outline</span>
                        </button>
                    </div>
                ))}
                {files.length === 0 && (
                    <p className="text-xs text-slate-400 text-center py-4">No local documents uploaded yet.</p>
                )}
            </div>

            <label className="border-2 border-dashed border-slate-200 rounded-2xl p-6 flex flex-col items-center justify-center text-center hover:border-primary/40 hover:bg-primary/[0.02] transition-all cursor-pointer">
                <input type="file" onChange={handleUpload} className="hidden" accept=".pdf,.txt,.md,.json,.csv,.pptx" />
                <span className={`material-icons-round text-3xl mb-2 ${uploading ? 'text-primary animate-spin' : 'text-slate-400'}`}>
                    {uploading ? 'hourglass_empty' : 'upload_file'}
                </span>
                <p className="font-bold text-xs text-slate-700 uppercase tracking-wider">
                    {uploading ? 'Indexing...' : 'Upload PDF / PPTX / TXT'}
                </p>
            </label>
        </div>
    )
}
