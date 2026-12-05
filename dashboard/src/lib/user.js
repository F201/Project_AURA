const STORAGE_KEY = 'aura_user_identity'

export function getOrCreateIdentity() {
    try {
        const stored = localStorage.getItem(STORAGE_KEY)
        if (stored && stored.trim()) return stored.trim()
    } catch {
        // SSR / test fallback
    }
    return 'aura-user'
}

export function setIdentity(name) {
    const clean = (name || '').trim() || 'aura-user'
    try {
        localStorage.setItem(STORAGE_KEY, clean)
    } catch {
        // ignore storage errors
    }
    return clean
}

export function getUserInitial(identity) {
    const name = (identity || getOrCreateIdentity()).trim()
    return (name[0] || 'A').toUpperCase()
}
