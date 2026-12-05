export const AI_SERVICE =
    import.meta.env.VITE_AI_SERVICE_URL ||
    `http://${window.location.hostname}:8001/api/v1`

export async function apiFetch(path, options = {}) {
    const res = await fetch(`${AI_SERVICE}${path}`, {
        headers: {
            ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
            ...(options.headers || {}),
        },
        ...options,
    })
    if (!res.ok) {
        const text = await res.text().catch(() => '')
        throw new Error(`API ${res.status}: ${text || res.statusText}`)
    }
    return res.json()
}
