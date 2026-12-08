export default function AvatarCues({ isSearching, searchLabel, activeExpr }) {
    return (
        <div className="pointer-events-none absolute inset-0 z-10 overflow-hidden">
            {isSearching ? (
                <div
                    key="searching-bubble"
                    className="aura-pop absolute left-[calc(50%+105px)] top-[13%] flex items-end gap-2"
                >
                    <div className="flex flex-col items-center gap-1.5 mb-1">
                        <span className="w-3.5 h-3.5 rounded-full bg-white/95 border-2 border-orange-200 shadow-sm translate-x-2" />
                        <span className="w-2.5 h-2.5 rounded-full bg-white/95 border-2 border-orange-200 shadow-sm" />
                    </div>
                    <div className="aura-float relative flex items-center gap-2.5 px-4 py-2.5 rounded-[24px] bg-white/95 border-2 border-orange-200/90 shadow-xl shadow-orange-500/15 backdrop-blur-md max-w-[230px]">
                        <svg viewBox="0 0 40 40" className="w-9 h-9 shrink-0" fill="none" aria-hidden="true">
                            <g className="aura-ray-pulse" stroke="#F97316" strokeWidth="2.4" strokeLinecap="round">
                                <line x1="20" y1="2.5" x2="20" y2="6.5" />
                                <line x1="7.5" y1="7.5" x2="10.3" y2="10.3" />
                                <line x1="32.5" y1="7.5" x2="29.7" y2="10.3" />
                                <line x1="3.5" y1="19" x2="7.2" y2="19" />
                                <line x1="36.5" y1="19" x2="32.8" y2="19" />
                            </g>
                            <path
                                d="M20 9.5C14.75 9.5 10.5 13.75 10.5 19C10.5 22.45 12.35 25.46 15.1 27.12C15.65 27.45 16 28.05 16 28.7V29.5C16 30.33 16.67 31 17.5 31H22.5C23.33 31 24 30.33 24 29.5V28.7C24 28.05 24.35 27.45 24.9 27.12C27.65 25.46 29.5 22.45 29.5 19C29.5 13.75 25.25 9.5 20 9.5Z"
                                fill="#FEF08A"
                                stroke="#F97316"
                                strokeWidth="2.2"
                                strokeLinejoin="round"
                            />
                            <path d="M17.2 21.5L19 18.2L21 20.4L22.8 17.5" stroke="#EA580C" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                            <line x1="16.5" y1="33.5" x2="23.5" y2="33.5" stroke="#64748B" strokeWidth="2.2" strokeLinecap="round" />
                            <line x1="18" y1="36.5" x2="22" y2="36.5" stroke="#94A3B8" strokeWidth="2.2" strokeLinecap="round" />
                        </svg>
                        <div className="flex flex-col min-w-0">
                            <span className="text-[11px] font-black uppercase tracking-[0.14em] text-[#f97316] leading-tight">
                                Searching
                            </span>
                            <span className="text-xs font-semibold text-slate-700 truncate">
                                {searchLabel || 'Looking it up...'}
                            </span>
                        </div>
                        <span className="flex items-center gap-0.5 ml-0.5 self-end mb-1">
                            <span className="w-1.5 h-1.5 rounded-full bg-[#f97316] animate-bounce" style={{ animationDelay: '0ms' }} />
                            <span className="w-1.5 h-1.5 rounded-full bg-[#f97316] animate-bounce" style={{ animationDelay: '150ms' }} />
                            <span className="w-1.5 h-1.5 rounded-full bg-[#f97316] animate-bounce" style={{ animationDelay: '300ms' }} />
                        </span>
                    </div>
                </div>
            ) : activeExpr === 'curious idle' ? (
                <div key="cue-curious" className="aura-pop absolute left-[calc(50%+105px)] top-[14%] flex items-end gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-white/95 border-2 border-orange-300 shadow-sm mb-1" />
                    <div className="aura-float flex items-center justify-center w-12 h-12 rounded-2xl bg-white/95 border-2 border-orange-300 shadow-lg shadow-orange-500/15 rotate-6">
                        <span className="text-2xl font-black text-[#f97316] leading-none">?</span>
                    </div>
                </div>
            ) : activeExpr === 'embarrassed' ? (
                <div key="cue-embarrassed" className="aura-pop absolute left-[calc(50%+102px)] top-[15%] flex items-end gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-white/95 border-2 border-rose-200 shadow-sm mb-1" />
                    <div className="aura-float flex items-center justify-center px-3.5 py-2 rounded-2xl bg-white/95 border-2 border-rose-200 shadow-lg shadow-rose-500/15 -rotate-6">
                        <span className="text-base font-black tracking-[0.14em] text-rose-400 leading-none">///</span>
                    </div>
                </div>
            ) : activeExpr === 'sad' ? (
                <div key="cue-sad" className="aura-pop absolute left-[calc(50%+104px)] top-[13%]">
                    <div className="aura-float flex flex-col items-center">
                        <svg viewBox="0 0 56 48" className="w-14 h-12 drop-shadow-sm" fill="none" aria-hidden="true">
                            <path
                                d="M16 28H41C45.97 28 50 24.19 50 19.5C50 15.05 46.37 11.39 41.78 11.03C40.19 6.36 35.75 3 30.5 3C24.3 3 19.2 7.67 18.58 13.68C13.73 14.17 10 18.08 10 22.8C10 25.67 12.69 28 16 28Z"
                                fill="#E2E8F0"
                                stroke="#64748B"
                                strokeWidth="2.2"
                                strokeLinejoin="round"
                            />
                            <g className="aura-drop-fall" stroke="#60A5FA" strokeWidth="2.4" strokeLinecap="round">
                                <line x1="21" y1="33" x2="19.5" y2="39" />
                                <line x1="30" y1="35" x2="28.5" y2="41" />
                                <line x1="39" y1="33" x2="37.5" y2="39" />
                            </g>
                        </svg>
                    </div>
                </div>
            ) : activeExpr === 'angry' ? (
                <div key="cue-angry" className="aura-pop absolute left-[calc(50%+96px)] top-[14%]">
                    <div className="aura-float flex items-center justify-center w-11 h-11 rounded-2xl bg-white/92 border-2 border-red-200 shadow-lg shadow-red-500/15">
                        <svg viewBox="0 0 36 36" className="w-7 h-7" fill="none" aria-hidden="true">
                            <path d="M14 7C14 11 11 14 7 14" stroke="#EF4444" strokeWidth="3.2" strokeLinecap="round" />
                            <path d="M22 7C22 11 25 14 29 14" stroke="#EF4444" strokeWidth="3.2" strokeLinecap="round" />
                            <path d="M14 29C14 25 11 22 7 22" stroke="#EF4444" strokeWidth="3.2" strokeLinecap="round" />
                            <path d="M22 29C22 25 25 22 29 22" stroke="#EF4444" strokeWidth="3.2" strokeLinecap="round" />
                        </svg>
                    </div>
                </div>
            ) : activeExpr === 'blush' ? (
                <div key="cue-blush" className="aura-pop absolute left-[calc(50%+102px)] top-[14%]">
                    <div className="aura-float flex items-center gap-1 px-2.5 py-1.5 rounded-2xl bg-white/92 border-2 border-rose-200 shadow-lg shadow-rose-500/15">
                        <svg viewBox="0 0 24 24" className="w-5 h-5" fill="#FB7185" aria-hidden="true">
                            <path d="M12 20.5C12 20.5 4 15.2 4 9.2C4 6.4 6.2 4.5 8.7 4.5C10.3 4.5 11.4 5.4 12 6.5C12.6 5.4 13.7 4.5 15.3 4.5C17.8 4.5 20 6.4 20 9.2C20 15.2 12 20.5 12 20.5Z" />
                        </svg>
                        <svg viewBox="0 0 20 20" className="w-4 h-4 -mt-2" fill="#FDA4AF" aria-hidden="true">
                            <path d="M10 2L11.8 7.5L17.5 9.5L11.8 11.5L10 17L8.2 11.5L2.5 9.5L8.2 7.5L10 2Z" />
                        </svg>
                    </div>
                </div>
            ) : null}
        </div>
    )
}
