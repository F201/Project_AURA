import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import PersonalityTuner from '../PersonalityTuner'

const mockApiFetch = vi.fn()
vi.mock('../../lib/api', () => ({
    apiFetch: (...args) => mockApiFetch(...args),
}))

const mockSettings = {
    provider: 'openrouter',
    model: 'deepseek/deepseek-v4.1-flash-1017',
    temperature: 0.7,
    language: 'id',
    system_prompt: 'Test ASE Lab prompt',
}

describe('PersonalityTuner Component', () => {
    beforeEach(() => {
        mockApiFetch.mockReset()
    })

    it('renders loaded settings without removed sliders or Anthropic', async () => {
        mockApiFetch.mockResolvedValueOnce(mockSettings)
        render(<PersonalityTuner />)

        expect(await screen.findByDisplayValue('deepseek/deepseek-v4.1-flash-1017')).toBeInTheDocument()
        expect(screen.getByDisplayValue('Test ASE Lab prompt')).toBeInTheDocument()

        // Removed controls must stay absent
        expect(screen.queryByText('Anthropic')).not.toBeInTheDocument()
        expect(screen.queryByText('Empathy')).not.toBeInTheDocument()
        expect(screen.queryByText('Humor')).not.toBeInTheDocument()
        expect(screen.queryByText('Formality')).not.toBeInTheDocument()
        expect(screen.queryByText('Response Depth')).not.toBeInTheDocument()
    })

    it('switches provider and saves updated settings via PUT /settings', async () => {
        mockApiFetch.mockResolvedValueOnce(mockSettings)
        mockApiFetch.mockResolvedValueOnce({ ...mockSettings, provider: 'groq', model: 'llama-3.3-70b-versatile' })

        render(<PersonalityTuner />)
        await screen.findByDisplayValue('deepseek/deepseek-v4.1-flash-1017')

        fireEvent.click(screen.getByText('Groq').closest('button'))
        const modelInput = screen.getByDisplayValue('deepseek/deepseek-v4.1-flash-1017')
        fireEvent.change(modelInput, { target: { value: 'llama-3.3-70b-versatile' } })

        fireEvent.click(screen.getByRole('button', { name: /Save Settings/i }))

        await waitFor(() => {
            expect(mockApiFetch).toHaveBeenCalledWith(
                '/settings',
                expect.objectContaining({ method: 'PUT' })
            )
        })

        const putCall = mockApiFetch.mock.calls.find(([, opts]) => opts?.method === 'PUT')
        const body = JSON.parse(putCall[1].body)
        expect(body.provider).toBe('groq')
        expect(body.model).toBe('llama-3.3-70b-versatile')
        expect(body.empathy).toBeUndefined()
        expect(body.humor).toBeUndefined()
        expect(body.formality).toBeUndefined()
    })

    it('renders loading skeleton before settings resolve', () => {
        mockApiFetch.mockImplementation(() => new Promise(() => {}))
        const { container } = render(<PersonalityTuner />)
        expect(container.querySelector('.animate-pulse')).toBeInTheDocument()
    })
})
