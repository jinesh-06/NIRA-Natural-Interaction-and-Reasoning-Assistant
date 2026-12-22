/**
 * Represents the UI interaction states of the NIRA voice assistant.
 */
export type AssistantState =
  | 'idle'
  | 'listening'
  | 'processing'
  | 'responding'
  | 'error';

/**
 * Display copy associated with a given assistant UI state.
 */
export interface AssistantStateCopy {
  actionLabel: string;
  statusMessage: string;
}

/**
 * Represents a selectable quick suggestion and its mock assistant reply.
 */
export interface QuickSuggestionItem {
  id: string;
  prompt: string;
  mockResponse: string;
}
