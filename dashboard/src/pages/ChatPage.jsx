import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { AI_SERVICE, apiFetch } from '../lib/api'
import Sidebar from '../components/Sidebar'
import ChatHeader from '../components/ChatHeader'
import ChatFeed from '../components/ChatFeed'
import ChatInput from '../components/ChatInput'
import CallOverlay from '../components/CallOverlay'
import { getOrCreateIdentity } from '../lib/user'

export default function ChatPage() {
    const [conversations, setConversations] = useState([])
    const [activeConvoId, setActiveConvoId] = useState(() => {
        try {
            return localStorage.getItem('aura_active_convo_id') || null
        } catch {
            return null
        }
    })
    const [messages, setMessages] = useState([])
    const [isCallActive, setIsCallActive] = useState(false)
    const [isSidebarOpen, setIsSidebarOpen] = useState(() => {
        try {
            if (window.innerWidth < 768) return false
            const saved = localStorage.getItem('aura_sidebar_open')
            return saved === null ? true : saved === 'true'
        } catch {
            return true
        }
    })
    const [isSending, setIsSending] = useState(false)

    const selectConvo = useCallback((id) => {
        setActiveConvoId(id)
        try {
            if (id) localStorage.setItem('aura_active_convo_id', id)
            else localStorage.removeItem('aura_active_convo_id')
        } catch {}
    }, [])

    const setSidebarOpen = useCallback((next) => {
        setIsSidebarOpen(prev => {
            const val = typeof next === 'function' ? next(prev) : next
            try { localStorage.setItem('aura_sidebar_open', String(val)) } catch {}
            return val
        })
    }, [])

    useEffect(() => {
        const onKey = (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
                e.preventDefault()
                setSidebarOpen(o => !o)
            }
        }
        window.addEventListener('keydown', onKey)
        return () => window.removeEventListener('keydown', onKey)
    }, [setSidebarOpen])
    const feedRef = useRef(null)
    const navigate = useNavigate()
    const sessionModifiedRef = useRef(false)
    const isSendingRef = useRef(false)

    const loadConversations = useCallback(async () => {
        try {
            const data = await apiFetch('/chat/conversations')
            if (data?.conversations) setConversations(data.conversations)
        } catch (err) {
            console.error('[AURA] Failed to load conversations:', err)
        }
    }, [])

    const loadMessages = useCallback(async (convoId) => {
        if (isSendingRef.current && activeConvoId === convoId) return
        try {
            const data = await apiFetch(`/chat/conversations/${convoId}/messages`)
            const rows = (data?.messages || []).map((m, idx) => ({
                id: m.id || `${convoId}-${idx}`,
                role: m.role === 'assistant' ? 'aura' : m.role,
                content: m.content,
                emotion: m.emotion || 'neutral',
                sources: m.sources || [],
                conversation_id: convoId,
            }))
            setActiveConvoId(current => {
                if (current === convoId) setMessages(rows)
                return current
            })
        } catch (err) {
            console.error('[AURA] Failed to load messages:', err)
        }
    }, [activeConvoId])

    useEffect(() => {
        loadConversations()
    }, [loadConversations])

    useEffect(() => {
        if (activeConvoId) {
            loadMessages(activeConvoId)
            sessionModifiedRef.current = false
        } else {
            setMessages([])
        }
    }, [activeConvoId, loadMessages])

    useEffect(() => {
        if (feedRef.current) {
            feedRef.current.scrollTo({ top: feedRef.current.scrollHeight, behavior: 'smooth' })
        }
    }, [messages])

    const finalizeSession = useCallback(async (convoId) => {
        if (!convoId || !sessionModifiedRef.current) return
        sessionModifiedRef.current = false
        try {
            const identity = getOrCreateIdentity()
            await apiFetch('/chat/persist', {
                method: 'POST',
                body: JSON.stringify({
                    conversation_id: convoId,
                    identity,
                    messages: [],
                }),
            })
        } catch (err) {
            console.error('[AURA] Persistence error:', err)
        }
    }, [])

    useEffect(() => {
        const handleVisibilityChange = () => {
            if (document.visibilityState === 'hidden' && activeConvoId) {
                finalizeSession(activeConvoId)
            }
        }
        document.addEventListener('visibilitychange', handleVisibilityChange)
        return () => document.removeEventListener('visibilitychange', handleVisibilityChange)
    }, [activeConvoId, finalizeSession])

    const handleDeleteConversation = async (id) => {
        try {
            await apiFetch(`/chat/conversations/${id}`, { method: 'DELETE' })
            setConversations(prev => prev.filter(c => c.id !== id))
            if (activeConvoId === id) {
                selectConvo(null)
                setMessages([])
            }
        } catch (err) {
            console.error('[AURA] Failed to delete conversation:', err)
        }
    }

    const handleNewChat = async () => {
        if (activeConvoId) finalizeSession(activeConvoId)
        try {
            const created = await apiFetch('/chat/conversations', {
                method: 'POST',
                body: JSON.stringify({ title: 'New Chat' }),
            })
            if (created?.id) {
                setConversations(prev => [created, ...prev])
                selectConvo(created.id)
                setMessages([])
            }
        } catch (err) {
            console.error('[AURA] Failed to create conversation:', err)
        }
    }

    const handleSend = useCallback(async (text) => {
        if (isSendingRef.current) return

        isSendingRef.current = true
        setIsSending(true)
        sessionModifiedRef.current = true

        let convoId = activeConvoId
        if (!convoId) {
            try {
                const created = await apiFetch('/chat/conversations', {
                    method: 'POST',
                    body: JSON.stringify({ title: text.slice(0, 50) }),
                })
                convoId = created.id
                selectConvo(convoId)
                setConversations(prev => [created, ...prev])
            } catch (err) {
                console.error('[AURA] Could not create conversation:', err)
                isSendingRef.current = false
                setIsSending(false)
                return
            }
        }

        const tempUserMsg = {
            id: `temp-${Date.now()}`,
            role: 'user',
            content: text,
            conversation_id: convoId,
        }
        setMessages(prev => [...prev, tempUserMsg])

        const identity = getOrCreateIdentity()
        try {
            const res = await fetch(`${AI_SERVICE}/chat`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text, conversation_id: convoId, identity, stream: true }),
            })

            if (!res.ok) throw new Error(`API error: ${res.status}`)

            const aiMsgId = `temp-ai-${Date.now()}`
            setMessages(prev => [...prev, {
                id: aiMsgId,
                role: 'aura',
                content: '',
                status: 'Menghubungkan ke AURA...',
                emotion: 'neutral',
                sources: [],
                tools_used: [],
                conversation_id: convoId,
            }])

            const reader = res.body.getReader()
            const decoder = new TextDecoder()
            let sseBuffer = ''
            let fullText = ''

            while (true) {
                const { done, value } = await reader.read()
                if (done) break

                sseBuffer += decoder.decode(value, { stream: true })
                const parts = sseBuffer.split('\n\n')
                sseBuffer = parts.pop() || ''

                for (const part of parts) {
                    const line = part.split('\n').find(l => l.startsWith('data: '))
                    if (!line) continue
                    const raw = line.slice(6).trim()
                    if (!raw || raw === '[DONE]') continue
                    try {
                        const ev = JSON.parse(raw)
                        if (ev.type === 'status') {
                            setMessages(prev => prev.map(m =>
                                m.id === aiMsgId ? { ...m, status: ev.message || '' } : m
                            ))
                        } else if (ev.type === 'tool' && ev.tool) {
                            setMessages(prev => prev.map(m =>
                                m.id === aiMsgId
                                    ? { ...m, tools_used: [...(m.tools_used || []), ev.tool] }
                                    : m
                            ))
                        } else if (ev.type === 'sources' && ev.sources) {
                            setMessages(prev => prev.map(m =>
                                m.id === aiMsgId ? { ...m, sources: ev.sources } : m
                            ))
                        } else if (ev.type === 'emotion' && ev.emotion) {
                            setMessages(prev => prev.map(m =>
                                m.id === aiMsgId ? { ...m, emotion: ev.emotion } : m
                            ))
                        } else if (ev.type === 'token' || ev.text) {
                            fullText += (ev.text || '')
                            setMessages(prev => prev.map(m =>
                                m.id === aiMsgId ? { ...m, content: fullText, status: '' } : m
                            ))
                        } else if (ev.type === 'done') {
                            setMessages(prev => prev.map(m =>
                                m.id === aiMsgId ? { ...m, status: '' } : m
                            ))
                        }
                    } catch {
                        // ignore malformed SSE chunk
                    }
                }
            }

            setTimeout(() => {
                loadConversations()
            }, 400)
        } catch (err) {
            console.error('[AURA] Chat error:', err)
            setMessages(prev => [...prev, {
                id: `temp-err-${Date.now()}`,
                role: 'aura',
                content: 'Hmm, koneksi ke layanan AI AURA sedang bermasalah. Coba lagi sebentar ya!',
                emotion: 'dizzy',
            }])
        } finally {
            isSendingRef.current = false
            setIsSending(false)
        }
    }, [activeConvoId, loadConversations])

    return (
        <div className="flex h-screen overflow-hidden bg-bg-light text-slate-900 font-sans selection:bg-primary/20 relative">
            {/* Mobile click-away backdrop */}
            {isSidebarOpen && (
                <div
                    onClick={() => setSidebarOpen(false)}
                    className="fixed inset-0 bg-slate-950/40 z-30 md:hidden"
                    aria-hidden="true"
                />
            )}

            <div
                aria-hidden={!isSidebarOpen}
                className={`fixed inset-y-0 left-0 z-40 md:static md:z-20 shrink-0 border-r border-slate-700/50 bg-slate-900 transition-all duration-200 overflow-hidden ${isSidebarOpen
                    ? 'w-[var(--sidebar-w)] translate-x-0'
                    : 'w-0 -translate-x-full md:translate-x-0 border-r-0 pointer-events-none invisible'
                    }`}
            >
                <div className="w-[var(--sidebar-w)] h-full">
                    <Sidebar
                        conversations={conversations}
                        activeId={activeConvoId}
                        onSelect={(id) => {
                            if (activeConvoId && id !== activeConvoId) finalizeSession(activeConvoId)
                            selectConvo(id)
                            if (window.innerWidth < 768) setSidebarOpen(false)
                        }}
                        onNewChat={() => {
                            handleNewChat()
                            if (window.innerWidth < 768) setSidebarOpen(false)
                        }}
                        onDelete={handleDeleteConversation}
                        onClose={() => setSidebarOpen(false)}
                    />
                </div>
            </div>

            <main className="flex-1 flex flex-col relative overflow-hidden">
                <ChatHeader
                    isSidebarOpen={isSidebarOpen}
                    onOpenSidebar={() => setSidebarOpen(true)}
                    onNewChat={handleNewChat}
                    activeTitle={conversations.find(c => c.id === activeConvoId)?.title}
                    onCallStart={() => {
                        if (activeConvoId) finalizeSession(activeConvoId)
                        setIsCallActive(true)
                    }}
                    isCallActive={isCallActive}
                    onTuningOpen={() => navigate('/admin')}
                />

                <div ref={feedRef} className="flex-1 overflow-y-auto px-6 py-8 custom-scrollbar">
                    <div className="max-w-3xl mx-auto w-full">
                        <ChatFeed messages={messages} onSuggestionClick={handleSend} />
                    </div>
                </div>

                <div className="p-6 bg-white border-t border-slate-100">
                    <div className="max-w-3xl mx-auto w-full">
                        <ChatInput onSend={handleSend} disabled={isSending} />
                    </div>
                </div>
            </main>

            {isCallActive && (
                <CallOverlay
                    onClose={() => setIsCallActive(false)}
                    conversationId={null}
                />
            )}
        </div>
    )
}
