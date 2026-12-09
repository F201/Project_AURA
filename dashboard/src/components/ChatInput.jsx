import { useState, useRef, useEffect } from 'react'

export default function ChatInput({ onSend, disabled }) {
    const [text, setText] = useState('')
    const [overflows, setOverflows] = useState(false)
    const textareaRef = useRef(null)

    useEffect(() => {
        const el = textareaRef.current
        if (!el) return
        el.style.height = 'auto'
        const maxH = 150
        const nextH = Math.min(el.scrollHeight, maxH)
        el.style.height = `${nextH}px`
        setOverflows(el.scrollHeight > maxH)
    }, [text])

    const handleSubmit = () => {
        const trimmed = text.trim()
        if (!trimmed || disabled) return
        onSend(trimmed)
        setText('')
    }

    const handleKeyDown = (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            handleSubmit()
        }
    }

    return (
        <div className="flex items-end gap-2.5 px-3 py-2.5 bg-white rounded-2xl border border-slate-200 shadow-xs transition-colors focus-within:border-primary/60 focus-within:ring-2 focus-within:ring-primary/15">
            <textarea
                ref={textareaRef}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Tanya AURA tentang riset, paper arXiv / Semantic Scholar, atau apa saja..."
                disabled={disabled}
                rows={1}
                className={`flex-1 bg-transparent text-[15px] leading-6 resize-none outline-none py-1.5 px-2.5 placeholder-slate-400 text-slate-800 disabled:opacity-50 ${overflows ? 'overflow-y-auto custom-scrollbar' : 'overflow-hidden'}`}
            />

            <button
                type="button"
                onClick={handleSubmit}
                disabled={!text.trim() || disabled}
                aria-label="Kirim pesan"
                className="flex items-center justify-center w-9 h-9 rounded-xl aura-gradient text-white transition-opacity disabled:opacity-30 cursor-pointer disabled:cursor-not-allowed shrink-0"
            >
                <span className="material-icons-round text-lg">
                    {disabled ? 'hourglass_top' : 'arrow_upward'}
                </span>
            </button>
        </div>
    )
}
