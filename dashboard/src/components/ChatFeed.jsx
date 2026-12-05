import { useState } from 'react'

const SOURCE_BADGE = {
    arxiv: { label: 'arXiv', cls: 'bg-red-50 text-red-600 border-red-200' },
    semantic_scholar: { label: 'Semantic Scholar', cls: 'bg-indigo-50 text-indigo-600 border-indigo-200' },
    firecrawl: { label: 'Firecrawl', cls: 'bg-orange-50 text-orange-600 border-orange-200' },
    knowledge_base: { label: 'Document', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
    web: { label: 'Web', cls: 'bg-slate-100 text-slate-600 border-slate-200' },
}

const STARTER_PROMPTS = [
    'Cari paper arXiv terbaru tentang automated software refactoring',
    'Cari paper Semantic Scholar paling banyak disitasi tentang LLM code review',
    'Jelaskan cara kerja riset rekayasa perangkat lunak modern di ASE Lab',
]

/** Lightweight inline markdown renderer (bold, code, links) without extra deps */
function renderInline(text) {
    const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/g)
    return parts.map((part, i) => {
        if (part.startsWith('**') && part.endsWith('**')) {
            return <strong key={i} className="font-bold text-slate-900">{part.slice(2, -2)}</strong>
        }
        if (part.startsWith('`') && part.endsWith('`')) {
            return <code key={i} className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-800 font-mono text-[13px]">{part.slice(1, -1)}</code>
        }
        const linkMatch = part.match(/^\[([^\]]+)\]\(([^)]+)\)$/)
        if (linkMatch) {
            return (
                <a key={i} href={linkMatch[2]} target="_blank" rel="noreferrer" className="text-primary underline hover:opacity-80">
                    {linkMatch[1]}
                </a>
            )
        }
        return part
    })
}

function FormattedMessage({ content, isUser }) {
    if (isUser) return <span className="whitespace-pre-wrap">{content}</span>
    const lines = (content || '').split('\n')
    return (
        <div className="space-y-1.5">
            {lines.map((line, idx) => {
                const trimmed = line.trim()
                if (!trimmed) return <div key={idx} className="h-1.5" />
                if (trimmed === '---') return <hr key={idx} className="border-slate-200 my-2" />
                if (trimmed.startsWith('### ')) {
                    return <h4 key={idx} className="text-sm font-bold text-slate-900 pt-1">{renderInline(trimmed.slice(4))}</h4>
                }
                if (trimmed.startsWith('## ')) {
                    return <h3 key={idx} className="text-base font-bold text-slate-900 pt-1">{renderInline(trimmed.slice(3))}</h3>
                }
                if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
                    return (
                        <div key={idx} className="flex gap-2 pl-1">
                            <span className="text-primary font-bold">•</span>
                            <span className="flex-1">{renderInline(trimmed.slice(2))}</span>
                        </div>
                    )
                }
                return <p key={idx}>{renderInline(line)}</p>
            })}
        </div>
    )
}

function CollapsibleTools({ tools }) {
    const [open, setOpen] = useState(false)
    if (!tools || tools.length === 0) return null
    return (
        <div className="w-full">
            <button
                type="button"
                onClick={() => setOpen(o => !o)}
                className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-100 hover:bg-slate-200/70 text-[11px] font-semibold text-slate-600 transition-colors cursor-pointer"
            >
                <span className="material-icons-round text-sm text-primary">travel_explore</span>
                <span>{tools.length} pencarian riset</span>
                <span className="material-icons-round text-sm">{open ? 'expand_less' : 'expand_more'}</span>
            </button>
            {open && (
                <div className="mt-2 space-y-1.5 pl-2 border-l-2 border-slate-200">
                    {tools.map((tool, idx) => (
                        <div key={idx} className="text-[11px] font-mono text-slate-500">
                            <span className="font-bold text-slate-700">{tool.name}</span>
                            <span className="mx-1.5 text-slate-300">—</span>
                            <span>{typeof tool.args === 'string' ? tool.args : (tool.args?.query || tool.args?.url || JSON.stringify(tool.args))}</span>
                        </div>
                    ))}
                </div>
            )}
        </div>
    )
}

export default function ChatFeed({ messages = [], onSuggestionClick }) {
    if (messages.length === 0) {
        return (
            <div className="flex flex-col items-center justify-center min-h-[62vh] text-center px-4">
                <div className="w-16 h-16 rounded-2xl aura-gradient flex items-center justify-center text-white mb-5 shadow-md">
                    <span className="material-icons-round text-3xl">auto_awesome</span>
                </div>
                <h2 className="text-2xl font-bold mb-2 tracking-tight text-slate-900">Project AURA — ASE Lab</h2>
                <p className="text-slate-500 max-w-md text-sm leading-relaxed mb-7">
                    Asisten riset &amp; maskot Advanced Software Engineering Laboratory.
                    Cari paper arXiv / Semantic Scholar, jelajahi web via Firecrawl, dan simpan memori riset secara lokal.
                </p>
                {onSuggestionClick && (
                    <div className="flex flex-col gap-2 w-full max-w-lg">
                        {STARTER_PROMPTS.map((prompt) => (
                            <button
                                key={prompt}
                                type="button"
                                onClick={() => onSuggestionClick(prompt)}
                                className="flex items-center gap-3 px-4 py-3 rounded-xl bg-white hover:bg-orange-50/50 border border-slate-200/90 hover:border-primary/40 text-xs font-medium text-slate-700 hover:text-slate-900 transition-colors cursor-pointer text-left"
                            >
                                <span className="material-icons-round text-base text-primary/80 shrink-0">search</span>
                                <span className="flex-1">{prompt}</span>
                                <span className="material-icons-round text-base text-slate-300 shrink-0">east</span>
                            </button>
                        ))}
                    </div>
                )}
            </div>
        )
    }

    return (
        <div className="space-y-8 pb-20">
            {messages.map((msg) => (
                <div key={msg.id} className={`flex gap-4 group ${msg.role === 'user' ? 'flex-row-reverse' : ''} animate-in slide-in-from-bottom-2 duration-300`}>
                    <div className={`w-9 h-9 rounded-xl flex-shrink-0 flex items-center justify-center text-[11px] font-black ${msg.role === 'user'
                        ? 'bg-slate-100 text-slate-500 border border-slate-200'
                        : 'aura-gradient text-white shadow-lg shadow-primary/20'
                        }`}>
                        {msg.role === 'user' ? 'ME' : 'AURA'}
                    </div>

                    <div className={`flex flex-col gap-2.5 max-w-[85%] lg:max-w-[78%] ${msg.role === 'user' ? 'items-end' : ''}`}>
                        {/* Live tool/thinking status */}
                        {msg.status && (
                            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 bg-orange-50 border border-orange-200/70 rounded-full text-xs font-medium text-primary w-fit">
                                <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                                <span>{msg.status}</span>
                            </div>
                        )}

                        {/* Compact collapsible tool trace */}
                        <CollapsibleTools tools={msg.tools_used} />

                        {/* Speech Bubble */}
                        {(msg.content || msg.role === 'user') && (
                            <div className={`px-5 py-4 rounded-3xl text-[15px] leading-relaxed shadow-sm ${msg.role === 'user'
                                ? 'bg-primary text-white rounded-tr-sm'
                                : 'bg-white text-slate-800 rounded-tl-sm border border-slate-100'
                                }`}>
                                <FormattedMessage content={msg.content} isUser={msg.role === 'user'} />
                            </div>
                        )}

                        {/* Research Source Cards */}
                        {msg.sources && msg.sources.length > 0 && (
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full mt-1">
                                {msg.sources.slice(0, 6).map((src, idx) => {
                                    const badge = SOURCE_BADGE[src.type] || SOURCE_BADGE.web
                                    const href = src.url || src.pdf_url
                                    const CardTag = href ? 'a' : 'div'
                                    const linkProps = href ? { href, target: '_blank', rel: 'noreferrer' } : {}
                                    return (
                                        <CardTag
                                            key={`src-${idx}`}
                                            {...linkProps}
                                            className="block p-3 bg-white border border-slate-200/80 hover:border-primary/40 rounded-2xl shadow-sm transition-all group/card"
                                        >
                                            <div className="flex items-center justify-between gap-2 mb-1.5">
                                                <span className={`text-[9px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full border ${badge.cls}`}>
                                                    {badge.label}
                                                </span>
                                                <div className="flex items-center gap-2 text-[10px] text-slate-400 font-semibold">
                                                    {src.year && <span>{src.year}</span>}
                                                    {typeof src.citations === 'number' && (
                                                        <span>{src.citations} sitasi</span>
                                                    )}
                                                </div>
                                            </div>
                                            <h4 className="text-xs font-bold text-slate-800 group-hover/card:text-primary line-clamp-2 leading-snug">
                                                {src.title}
                                            </h4>
                                            {src.authors?.length > 0 && (
                                                <p className="text-[10px] text-slate-400 mt-1 truncate">
                                                    {src.authors.join(', ')}
                                                </p>
                                            )}
                                            {!href && src.snippet && (
                                                <p className="text-[11px] text-slate-500 mt-1 line-clamp-2 leading-relaxed">
                                                    {src.snippet}
                                                </p>
                                            )}
                                        </CardTag>
                                    )
                                })}
                            </div>
                        )}

                        {/* Emotion Tag */}
                        {msg.role === 'aura' && msg.emotion && msg.content && (
                            <div className="flex items-center gap-1.5 px-3 py-1 bg-slate-100 rounded-full w-fit">
                                <span className="w-1.5 h-1.5 rounded-full bg-primary" />
                                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">{msg.emotion}</span>
                            </div>
                        )}
                    </div>
                </div>
            ))}
        </div>
    )
}
