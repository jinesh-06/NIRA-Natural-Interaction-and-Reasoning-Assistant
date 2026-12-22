import { QuickSuggestionItem } from '../types/assistant';

/**
 * Local mock suggestions for Day 3 UI interaction testing.
 */
export const QUICK_SUGGESTIONS: QuickSuggestionItem[] = [
  {
    id: 'capabilities',
    prompt: 'What can you help me with?',
    mockResponse:
      'I can help you organize tasks, answer questions, draft quick notes, and walk through ideas step by step.',
  },
  {
    id: 'daily-plan',
    prompt: 'Help me plan my priorities for today.',
    mockResponse:
      'Start with your highest-focus task for 45 minutes, group quick messages next, and review open items before wrapping up.',
  },
  {
    id: 'summary',
    prompt: 'Give me a quick focus tip.',
    mockResponse:
      'Pick one concrete milestone to finish before checking notifications—small completed loops build steady momentum.',
  },
  {
    id: 'brainstorm',
    prompt: 'Suggest a quick break activity.',
    mockResponse:
      'Step away from the screen for five minutes, stretch your shoulders, and hydrate before starting your next session.',
  },
];

/**
 * Local mock voice prompts cycled when testing the microphone flow.
 */
export const MOCK_VOICE_INTERACTIONS: QuickSuggestionItem[] = [
  {
    id: 'voice-status',
    prompt: 'Hey NIRA, give me a quick status check.',
    mockResponse:
      'All local UI states are ready. Tap another suggestion or the microphone to preview additional mock flows.',
  },
  {
    id: 'voice-reminder',
    prompt: 'Remind me what to focus on next.',
    mockResponse:
      'Your next focus block is clear—choose one priority task and keep distractions muted for the next 25 minutes.',
  },
];
