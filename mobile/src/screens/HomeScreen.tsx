import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StatusBar as RNStatusBar,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { Header } from '../components/Header';
import { Greeting } from '../components/Greeting';
import { MicrophoneButton } from '../components/MicrophoneButton';
import { QuickSuggestion } from '../components/QuickSuggestion';
import { Footer } from '../components/Footer';
import { ChatInput } from '../components/ChatInput';
import {
  ChatMessageList,
  ChatResponseMeta,
} from '../components/ChatMessageList';
import { ChatSessionsModal } from '../components/ChatSessionsModal';
import { MemoriesModal } from '../components/MemoriesModal';
import { getDefaultApiBaseUrl, normalizeBaseUrl } from '../config/api';
import { COLORS } from '../constants/colors';
import {
  MOCK_VOICE_INTERACTIONS,
  QUICK_SUGGESTIONS,
} from '../constants/suggestions';
import {
  activateAssistant,
  createChatSession,
  deactivateAssistant,
  deleteMemory,
  getChatMessages,
  listChatSessions,
  listMemories,
  sendChatMessage,
  syncBackendState,
} from '../services/niraApi';
import {
  ChatMessageResponse,
  ChatSessionResponse,
  HealthResponse,
  NiraApiError,
  UserMemoryResponse,
} from '../types/api';
import { AssistantState } from '../types/assistant';

const RESPONDING_RESET_MS = 2500;

function formatUpdatedAt(isoTimestamp: string | null): string {
  if (!isoTimestamp) {
    return 'Not synced';
  }
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return isoTimestamp;
  }
  return parsed.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function toFriendlyErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof NiraApiError) {
    if (error.code === 'TIMEOUT') {
      return 'The AI assistant took too long to respond. Please try again.';
    }
    if (error.code === 'NETWORK_ERROR') {
      return error.message;
    }
    if (error.code === 'ASSISTANT_INACTIVE' || error.statusCode === 409) {
      return 'NIRA assistant is inactive on the backend. Activate NIRA to send messages.';
    }
    return error.message;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}

export const HomeScreen: React.FC = () => {
  const { height } = useWindowDimensions();
  const isCompactScreen = height < 740;

  const [assistantState, setAssistantState] = useState<AssistantState>('idle');
  const [suggestionIndex, setSuggestionIndex] = useState(0);
  const [voiceIndex, setVoiceIndex] = useState(0);

  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageResponse[]>([]);
  const [draftMessage, setDraftMessage] = useState('');
  const [lastResponseMeta, setLastResponseMeta] =
    useState<ChatResponseMeta | null>(null);
  const [lastFailedPrompt, setLastFailedPrompt] = useState<string | null>(null);
  const [lastFailedSession, setLastFailedSession] =
    useState<ChatSessionResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSendingChat, setIsSendingChat] = useState(false);

  const [isSessionsModalVisible, setIsSessionsModalVisible] = useState(false);
  const [chatSessions, setChatSessions] = useState<ChatSessionResponse[]>([]);
  const [isLoadingSessions, setIsLoadingSessions] = useState(false);
  const [sessionsError, setSessionsError] = useState<string | null>(null);
  const [isLoadingMessages, setIsLoadingMessages] = useState(false);

  const [isSettingsVisible, setIsSettingsVisible] = useState(false);
  const [simulateError, setSimulateError] = useState(false);

  const [isMemoriesModalVisible, setIsMemoriesModalVisible] = useState(false);
  const [memories, setMemories] = useState<UserMemoryResponse[]>([]);
  const [isLoadingMemories, setIsLoadingMemories] = useState(false);
  const [deletingMemoryId, setDeletingMemoryId] = useState<string | null>(null);
  const [memoriesError, setMemoriesError] = useState<string | null>(null);

  const [apiBaseUrl, setApiBaseUrl] = useState<string>(() =>
    getDefaultApiBaseUrl()
  );
  const [draftBaseUrl, setDraftBaseUrl] = useState<string>(() =>
    getDefaultApiBaseUrl()
  );
  const [isOnline, setIsOnline] = useState(false);
  const [isSyncing, setIsSyncing] = useState(true);
  const [isTogglingAssistant, setIsTogglingAssistant] = useState(false);
  const [backendHealth, setBackendHealth] = useState<HealthResponse | null>(
    null
  );
  const [isAssistantActive, setIsAssistantActive] = useState(false);
  const [assistantUpdatedAt, setAssistantUpdatedAt] = useState<string | null>(
    null
  );
  const [backendStatusError, setBackendStatusError] = useState<string | null>(
    null
  );

  const isMountedRef = useRef(true);
  const resetTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const syncControllerRef = useRef<AbortController | null>(null);
  const chatControllerRef = useRef<AbortController | null>(null);
  const sessionsControllerRef = useRef<AbortController | null>(null);
  const messagesControllerRef = useRef<AbortController | null>(null);
  const memoriesControllerRef = useRef<AbortController | null>(null);
  const chatRequestIdRef = useRef(0);
  const messagesRequestIdRef = useRef(0);
  const activeSessionIdRef = useRef<string | null>(null);
  const isLoadingMessagesRef = useRef(false);
  const isSendingRef = useRef(false);

  const setActiveSession = useCallback((nextSessionId: string | null) => {
    activeSessionIdRef.current = nextSessionId;
    setActiveSessionId(nextSessionId);
  }, []);

  const clearResetTimer = useCallback(() => {
    if (resetTimerRef.current !== null) {
      clearTimeout(resetTimerRef.current);
      resetTimerRef.current = null;
    }
  }, []);

  const cancelInFlightChat = useCallback(() => {
    chatRequestIdRef.current += 1;
    if (chatControllerRef.current) {
      chatControllerRef.current.abort();
      chatControllerRef.current = null;
    }
    isSendingRef.current = false;
  }, []);

  const cancelInFlightMessages = useCallback(() => {
    messagesRequestIdRef.current += 1;
    if (messagesControllerRef.current) {
      messagesControllerRef.current.abort();
      messagesControllerRef.current = null;
    }
    isLoadingMessagesRef.current = false;
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      clearResetTimer();
      cancelInFlightChat();
      cancelInFlightMessages();
      if (syncControllerRef.current) {
        syncControllerRef.current.abort();
        syncControllerRef.current = null;
      }
      if (sessionsControllerRef.current) {
        sessionsControllerRef.current.abort();
        sessionsControllerRef.current = null;
      }
      if (memoriesControllerRef.current) {
        memoriesControllerRef.current.abort();
        memoriesControllerRef.current = null;
      }
    };
  }, [cancelInFlightChat, cancelInFlightMessages, clearResetTimer]);

  const refreshBackendConnection = useCallback(
    async (targetBaseUrl: string): Promise<boolean> => {
      if (syncControllerRef.current) {
        syncControllerRef.current.abort();
      }
      const controller = new AbortController();
      syncControllerRef.current = controller;

      if (isMountedRef.current) {
        setIsSyncing(true);
        setBackendStatusError(null);
      }

      try {
        const result = await syncBackendState({
          baseUrl: targetBaseUrl,
          signal: controller.signal,
        });
        if (!isMountedRef.current || controller.signal.aborted) {
          return false;
        }
        setBackendHealth(result.health);
        setIsOnline(true);
        setIsAssistantActive(result.assistant.is_active);
        setAssistantUpdatedAt(result.assistant.updated_at);
        setBackendStatusError(null);
        return true;
      } catch (error) {
        if (
          !isMountedRef.current ||
          controller.signal.aborted ||
          (error instanceof NiraApiError && error.code === 'ABORTED')
        ) {
          return false;
        }
        setIsOnline(false);
        setBackendHealth(null);
        setBackendStatusError(
          toFriendlyErrorMessage(
            error,
            `Unable to reach NIRA backend at ${targetBaseUrl}.`
          )
        );
        return false;
      } finally {
        if (syncControllerRef.current === controller) {
          syncControllerRef.current = null;
          if (isMountedRef.current) {
            setIsSyncing(false);
          }
        }
      }
    },
    []
  );

  useEffect(() => {
    void refreshBackendConnection(apiBaseUrl);
  }, [apiBaseUrl, refreshBackendConnection]);

  const handleToggleAssistant = useCallback(
    async (nextActive: boolean): Promise<boolean> => {
      if (isTogglingAssistant) {
        return false;
      }
      setIsTogglingAssistant(true);
      setBackendStatusError(null);

      try {
        const updated = nextActive
          ? await activateAssistant({ baseUrl: apiBaseUrl })
          : await deactivateAssistant({ baseUrl: apiBaseUrl });

        if (!isMountedRef.current) {
          return false;
        }
        setIsOnline(true);
        setIsAssistantActive(updated.is_active);
        setAssistantUpdatedAt(updated.updated_at);
        if (updated.is_active && assistantState === 'error') {
          setErrorMessage(null);
          setAssistantState('idle');
        }
        return true;
      } catch (error) {
        if (!isMountedRef.current) {
          return false;
        }
        const message = toFriendlyErrorMessage(
          error,
          'Failed to update assistant state on backend.'
        );
        setBackendStatusError(message);
        if (error instanceof NiraApiError && error.statusCode === null) {
          setIsOnline(false);
        }
        return false;
      } finally {
        if (isMountedRef.current) {
          setIsTogglingAssistant(false);
        }
      }
    },
    [apiBaseUrl, assistantState, isTogglingAssistant]
  );

  const fetchChatSessions = useCallback(async (targetBaseUrl: string) => {
    if (sessionsControllerRef.current) {
      sessionsControllerRef.current.abort();
    }
    const controller = new AbortController();
    sessionsControllerRef.current = controller;

    if (isMountedRef.current) {
      setIsLoadingSessions(true);
      setSessionsError(null);
    }

    try {
      const sessions = await listChatSessions(
        { limit: 50, offset: 0 },
        { baseUrl: targetBaseUrl, signal: controller.signal }
      );
      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }
      setChatSessions(sessions);
      setSessionsError(null);
    } catch (error) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        (error instanceof NiraApiError && error.code === 'ABORTED')
      ) {
        return;
      }
      setSessionsError(
        toFriendlyErrorMessage(error, 'Failed to load conversation history.')
      );
    } finally {
      if (sessionsControllerRef.current === controller) {
        sessionsControllerRef.current = null;
        if (isMountedRef.current) {
          setIsLoadingSessions(false);
        }
      }
    }
  }, []);

  const handleOpenSessionsModal = useCallback(() => {
    setIsSessionsModalVisible(true);
    void fetchChatSessions(apiBaseUrl);
  }, [apiBaseUrl, fetchChatSessions]);

  const fetchMemories = useCallback(async (targetBaseUrl: string) => {
    if (memoriesControllerRef.current) {
      memoriesControllerRef.current.abort();
    }
    const controller = new AbortController();
    memoriesControllerRef.current = controller;

    if (isMountedRef.current) {
      setIsLoadingMemories(true);
      setMemoriesError(null);
    }

    try {
      const items = await listMemories(
        { limit: 100 },
        { baseUrl: targetBaseUrl, signal: controller.signal }
      );
      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }
      setMemories(items);
      setMemoriesError(null);
    } catch (error) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        (error instanceof NiraApiError && error.code === 'ABORTED')
      ) {
        return;
      }
      setMemoriesError(
        toFriendlyErrorMessage(error, 'Failed to load personal memories.')
      );
    } finally {
      if (memoriesControllerRef.current === controller) {
        memoriesControllerRef.current = null;
        if (isMountedRef.current) {
          setIsLoadingMemories(false);
        }
      }
    }
  }, []);

  const handleOpenMemoriesModal = useCallback(() => {
    setIsSettingsVisible(false);
    setIsMemoriesModalVisible(true);
    void fetchMemories(apiBaseUrl);
  }, [apiBaseUrl, fetchMemories]);

  const handleDeleteMemory = useCallback(
    async (memoryId: string) => {
      if (deletingMemoryId !== null) {
        return;
      }
      setDeletingMemoryId(memoryId);
      setMemoriesError(null);
      try {
        await deleteMemory(memoryId, { baseUrl: apiBaseUrl });
        if (!isMountedRef.current) {
          return;
        }
        setMemories((prev) => prev.filter((item) => item.id !== memoryId));
      } catch (error) {
        if (!isMountedRef.current) {
          return;
        }
        setMemoriesError(
          toFriendlyErrorMessage(error, 'Failed to delete memory.')
        );
      } finally {
        if (isMountedRef.current) {
          setDeletingMemoryId(null);
        }
      }
    },
    [apiBaseUrl, deletingMemoryId]
  );

  const handleNewChat = useCallback(() => {
    clearResetTimer();
    cancelInFlightChat();
    cancelInFlightMessages();
    setActiveSession(null);
    setMessages([]);
    setLastResponseMeta(null);
    setLastFailedPrompt(null);
    setLastFailedSession(null);
    setErrorMessage(null);
    setIsSendingChat(false);
    setIsLoadingMessages(false);
    setIsSessionsModalVisible(false);
    setAssistantState('idle');
  }, [
    cancelInFlightChat,
    cancelInFlightMessages,
    clearResetTimer,
    setActiveSession,
  ]);

  const handleSelectSession = useCallback(
    async (session: ChatSessionResponse) => {
      clearResetTimer();
      cancelInFlightChat();
      cancelInFlightMessages();

      const requestId = messagesRequestIdRef.current;
      const controller = new AbortController();
      messagesControllerRef.current = controller;
      isLoadingMessagesRef.current = true;

      setIsSessionsModalVisible(false);
      setActiveSession(session.id);
      setMessages([]);
      setLastResponseMeta(null);
      setLastFailedPrompt(null);
      setLastFailedSession(null);
      setErrorMessage(null);
      setIsSendingChat(false);
      setIsLoadingMessages(true);
      setAssistantState('idle');

      try {
        const history = await getChatMessages(
          session.id,
          { limit: 100 },
          { baseUrl: apiBaseUrl, signal: controller.signal }
        );
        if (
          !isMountedRef.current ||
          controller.signal.aborted ||
          messagesRequestIdRef.current !== requestId
        ) {
          return;
        }
        setMessages(history);
        setLastFailedSession(null);
        setIsOnline(true);
      } catch (error) {
        if (
          !isMountedRef.current ||
          controller.signal.aborted ||
          messagesRequestIdRef.current !== requestId ||
          (error instanceof NiraApiError && error.code === 'ABORTED')
        ) {
          return;
        }
        if (error instanceof NiraApiError && error.code === 'NETWORK_ERROR') {
          setIsOnline(false);
        }
        setLastFailedSession(session);
        setErrorMessage(
          toFriendlyErrorMessage(
            error,
            'Failed to load messages for this conversation.'
          )
        );
        setAssistantState('error');
      } finally {
        if (messagesControllerRef.current === controller) {
          messagesControllerRef.current = null;
          isLoadingMessagesRef.current = false;
          if (isMountedRef.current) {
            setIsLoadingMessages(false);
          }
        }
      }
    },
    [
      apiBaseUrl,
      cancelInFlightChat,
      cancelInFlightMessages,
      clearResetTimer,
      setActiveSession,
    ]
  );

  const sendPromptToBackend = useCallback(
    async (
      rawPrompt: string,
      options?: { clearDraftOnSuccess?: boolean }
    ): Promise<void> => {
      const cleanedPrompt = rawPrompt.trim();
      if (
        !cleanedPrompt ||
        isSendingRef.current ||
        isLoadingMessagesRef.current
      ) {
        return;
      }

      clearResetTimer();
      setErrorMessage(null);
      setLastFailedPrompt(null);
      setLastFailedSession(null);

      if (simulateError) {
        setLastFailedPrompt(cleanedPrompt);
        setAssistantState('error');
        setErrorMessage(
          'Simulated response error. Disable Simulate Error in Settings or retry.'
        );
        return;
      }

      if (!isOnline) {
        setLastFailedPrompt(cleanedPrompt);
        setAssistantState('error');
        setErrorMessage(
          backendStatusError ??
            `NIRA backend is offline (${apiBaseUrl}). Start Uvicorn or verify Backend URL in Settings.`
        );
        return;
      }

      if (!isAssistantActive) {
        setLastFailedPrompt(cleanedPrompt);
        setAssistantState('error');
        setErrorMessage(
          'NIRA assistant is inactive on the backend. Activate NIRA to send messages.'
        );
        return;
      }

      const requestId = chatRequestIdRef.current + 1;
      chatRequestIdRef.current = requestId;
      const controller = new AbortController();
      chatControllerRef.current = controller;
      isSendingRef.current = true;

      setIsSendingChat(true);
      setAssistantState('processing');

      try {
        let sessionId = activeSessionIdRef.current;
        let createdNewSession = false;
        if (!sessionId) {
          const created = await createChatSession(
            { title: cleanedPrompt.slice(0, 60) },
            { baseUrl: apiBaseUrl, signal: controller.signal }
          );
          if (
            !isMountedRef.current ||
            controller.signal.aborted ||
            chatRequestIdRef.current !== requestId
          ) {
            return;
          }
          sessionId = created.id;
          createdNewSession = true;
          setActiveSession(sessionId);
          setChatSessions((prev) => [
            created,
            ...prev.filter((item) => item.id !== created.id),
          ]);
        }

        const turn = await sendChatMessage(
          sessionId,
          { content: cleanedPrompt },
          { baseUrl: apiBaseUrl, signal: controller.signal }
        );

        if (
          !isMountedRef.current ||
          controller.signal.aborted ||
          chatRequestIdRef.current !== requestId ||
          activeSessionIdRef.current !== sessionId
        ) {
          return;
        }

        setIsOnline(true);
        setMessages((prev) => [
          ...prev,
          turn.user_message,
          turn.assistant_message,
        ]);
        setChatSessions((prev) => [
          turn.session,
          ...prev.filter((item) => item.id !== turn.session.id),
        ]);
        if (createdNewSession) {
          void fetchChatSessions(apiBaseUrl);
        }
        setLastResponseMeta({
          provider: turn.provider,
          model: turn.model,
          latencyMs: turn.latency_ms,
        });
        setLastFailedPrompt(null);
        if (options?.clearDraftOnSuccess) {
          setDraftMessage('');
        }
        setAssistantState('responding');

        resetTimerRef.current = setTimeout(() => {
          resetTimerRef.current = null;
          if (isMountedRef.current) {
            setAssistantState('idle');
          }
        }, RESPONDING_RESET_MS);
      } catch (error) {
        if (
          !isMountedRef.current ||
          controller.signal.aborted ||
          chatRequestIdRef.current !== requestId ||
          (error instanceof NiraApiError && error.code === 'ABORTED')
        ) {
          return;
        }

        if (error instanceof NiraApiError) {
          if (error.statusCode === 409 || error.code === 'ASSISTANT_INACTIVE') {
            setIsAssistantActive(false);
          }
          if (error.code === 'NETWORK_ERROR') {
            setIsOnline(false);
          }
        }

        setLastFailedPrompt(cleanedPrompt);
        setAssistantState('error');
        setErrorMessage(
          toFriendlyErrorMessage(
            error,
            'Failed to receive a response from NIRA backend.'
          )
        );
      } finally {
        if (chatControllerRef.current === controller) {
          chatControllerRef.current = null;
          isSendingRef.current = false;
          if (isMountedRef.current) {
            setIsSendingChat(false);
          }
        }
      }
    },
    [
      apiBaseUrl,
      backendStatusError,
      clearResetTimer,
      fetchChatSessions,
      isAssistantActive,
      isOnline,
      setActiveSession,
      simulateError,
    ]
  );

  const handleSendDraft = () => {
    void sendPromptToBackend(draftMessage, { clearDraftOnSuccess: true });
  };

  const handleMicrophonePress = () => {
    if (isSendingChat || isLoadingMessages) {
      return;
    }

    if (assistantState === 'idle') {
      clearResetTimer();
      setErrorMessage(null);
      setAssistantState('listening');
      return;
    }

    if (assistantState === 'listening') {
      const voiceSample = MOCK_VOICE_INTERACTIONS[voiceIndex];
      setVoiceIndex((prev) => (prev + 1) % MOCK_VOICE_INTERACTIONS.length);
      void sendPromptToBackend(voiceSample.prompt);
      return;
    }

    if (assistantState === 'responding' || assistantState === 'error') {
      clearResetTimer();
      setErrorMessage(null);
      setAssistantState('idle');
    }
  };

  const handleSuggestionPress = () => {
    if (isSendingChat || isLoadingMessages) {
      return;
    }
    const selected = QUICK_SUGGESTIONS[suggestionIndex];
    setSuggestionIndex((prev) => (prev + 1) % QUICK_SUGGESTIONS.length);
    void sendPromptToBackend(selected.prompt);
  };

  const handleDismissError = () => {
    setErrorMessage(null);
    setLastFailedPrompt(null);
    setLastFailedSession(null);
    if (assistantState === 'error') {
      setAssistantState('idle');
    }
  };

  const handleRetryLastPrompt = async () => {
    if (!isOnline) {
      const reconnected = await refreshBackendConnection(apiBaseUrl);
      if (!reconnected) {
        return;
      }
    }
    if (lastFailedSession !== null) {
      await handleSelectSession(lastFailedSession);
      return;
    }
    if (!lastFailedPrompt) {
      handleDismissError();
      return;
    }
    const shouldClearDraft =
      draftMessage.trim() === lastFailedPrompt.trim();
    await sendPromptToBackend(lastFailedPrompt, {
      clearDraftOnSuccess: shouldClearDraft,
    });
  };

  const handleApplyBaseUrl = () => {
    const normalized = normalizeBaseUrl(draftBaseUrl);
    if (!normalized) {
      setBackendStatusError('Backend URL cannot be empty.');
      return;
    }
    setDraftBaseUrl(normalized);
    if (normalized !== apiBaseUrl) {
      setChatSessions([]);
      setSessionsError(null);
      setMemories([]);
      setMemoriesError(null);
      handleNewChat();
      setApiBaseUrl(normalized);
    } else {
      void refreshBackendConnection(normalized);
    }
  };

  const handleResetBaseUrl = () => {
    const defaultUrl = getDefaultApiBaseUrl();
    setDraftBaseUrl(defaultUrl);
    if (defaultUrl !== apiBaseUrl) {
      setChatSessions([]);
      setSessionsError(null);
      setMemories([]);
      setMemoriesError(null);
      handleNewChat();
      setApiBaseUrl(defaultUrl);
    } else {
      void refreshBackendConnection(defaultUrl);
    }
  };

  const currentSuggestion = QUICK_SUGGESTIONS[suggestionIndex];
  const androidTopInset =
    Platform.OS === 'android' ? (RNStatusBar.currentHeight ?? 24) + 12 : 15;

  const statusPillLabel = isSyncing
    ? 'SYNCING BACKEND...'
    : !isOnline
      ? 'BACKEND OFFLINE (TAP TO RETRY)'
      : isAssistantActive
        ? 'ASSISTANT ACTIVE • TAP TO PAUSE'
        : 'ASSISTANT INACTIVE • TAP TO ACTIVATE';

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="light" />

      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          contentContainerStyle={[
            styles.scrollContent,
            { paddingTop: androidTopInset },
          ]}
          showsVerticalScrollIndicator={false}
          bounces={false}
          keyboardShouldPersistTaps="handled"
        >
          <Header
            isOnline={isOnline}
            statusLabel={isSyncing ? 'CHECKING' : undefined}
          />

          <View style={styles.backendPillRow}>
            <Pressable
              onPress={() => {
                if (!isOnline) {
                  void refreshBackendConnection(apiBaseUrl);
                  return;
                }
                void handleToggleAssistant(!isAssistantActive);
              }}
              disabled={isSyncing || isTogglingAssistant}
              accessibilityRole="button"
              accessibilityLabel={statusPillLabel}
              style={({ pressed }) => [
                styles.backendPill,
                isOnline && isAssistantActive && styles.backendPillActive,
                !isOnline && !isSyncing && styles.backendPillOffline,
                pressed && styles.buttonPressed,
              ]}
            >
              {isSyncing || isTogglingAssistant ? (
                <ActivityIndicator
                  size="small"
                  color={COLORS.textAccent}
                  style={styles.pillSpinner}
                />
              ) : (
                <View
                  style={[
                    styles.pillDot,
                    isOnline && isAssistantActive
                      ? styles.pillDotActive
                      : !isOnline
                        ? styles.pillDotOffline
                        : styles.pillDotInactive,
                  ]}
                />
              )}
              <Text style={styles.backendPillText}>{statusPillLabel}</Text>
            </Pressable>
          </View>

          <View
            style={[
              styles.greetingSection,
              isCompactScreen && styles.greetingSectionCompact,
            ]}
          >
            <Greeting />
          </View>

          <View
            style={[
              styles.microphoneSection,
              isCompactScreen && styles.microphoneSectionCompact,
            ]}
          >
            <MicrophoneButton
              state={assistantState}
              onPress={handleMicrophonePress}
            />
          </View>

          <View style={styles.chatSection}>
            <View style={styles.chatHeader}>
              <Text style={styles.chatTitle}>AI CHAT</Text>
              <View style={styles.chatHeaderActions}>
                <Pressable
                  onPress={handleOpenSessionsModal}
                  accessibilityRole="button"
                  accessibilityLabel="Open conversation history"
                  hitSlop={8}
                >
                  <Text style={styles.chatActionText}>History</Text>
                </Pressable>
                {(messages.length > 0 || activeSessionId !== null) && (
                  <Pressable
                    onPress={handleNewChat}
                    accessibilityRole="button"
                    accessibilityLabel="Start a new chat session"
                    hitSlop={8}
                  >
                    <Text style={styles.newChatText}>New Chat</Text>
                  </Pressable>
                )}
              </View>
            </View>

            <ChatMessageList
              messages={messages}
              isLoading={isSendingChat || isLoadingMessages}
              loadingText={
                isLoadingMessages
                  ? 'Loading messages...'
                  : 'NIRA is thinking...'
              }
              lastResponseMeta={lastResponseMeta}
              maxHeight={280}
            />

            {errorMessage !== null && (
              <View
                style={styles.errorBanner}
                accessibilityLiveRegion="polite"
              >
                <View style={styles.errorHeader}>
                  <Text style={styles.errorLabel}>CHAT ERROR</Text>
                  <Pressable
                    onPress={handleDismissError}
                    accessibilityRole="button"
                    accessibilityLabel="Dismiss error"
                    hitSlop={8}
                  >
                    <Text style={styles.dismissText}>Dismiss</Text>
                  </Pressable>
                </View>
                <Text style={styles.errorText}>{errorMessage}</Text>
                <View style={styles.errorActions}>
                  {(lastFailedPrompt !== null || lastFailedSession !== null) && (
                    <Pressable
                      onPress={() => void handleRetryLastPrompt()}
                      disabled={isSendingChat || isSyncing || isLoadingMessages}
                      accessibilityRole="button"
                      accessibilityLabel={
                        lastFailedSession !== null
                          ? 'Retry loading conversation'
                          : 'Retry last message'
                      }
                      style={({ pressed }) => [
                        styles.retryButton,
                        pressed && styles.buttonPressed,
                      ]}
                    >
                      <Text style={styles.retryButtonText}>Try Again</Text>
                    </Pressable>
                  )}

                  {isOnline && !isAssistantActive && (
                    <Pressable
                      onPress={() => void handleToggleAssistant(true)}
                      disabled={isTogglingAssistant}
                      accessibilityRole="button"
                      accessibilityLabel="Activate NIRA assistant"
                      style={({ pressed }) => [
                        styles.activateInlineButton,
                        pressed && styles.buttonPressed,
                      ]}
                    >
                      <Text style={styles.retryButtonText}>Activate NIRA</Text>
                    </Pressable>
                  )}
                </View>
              </View>
            )}

            <View style={styles.chatInputWrapper}>
              <ChatInput
                value={draftMessage}
                onChangeText={setDraftMessage}
                onSend={handleSendDraft}
                isSending={isSendingChat}
                disabled={isSyncing || isLoadingMessages}
              />
            </View>
          </View>

          <View
            style={[
              styles.suggestionSection,
              isCompactScreen && styles.suggestionSectionCompact,
            ]}
          >
            <QuickSuggestion
              suggestion={currentSuggestion.prompt}
              onPress={handleSuggestionPress}
              disabled={isSendingChat || isLoadingMessages}
            />
          </View>

          <View style={styles.footerSection}>
            <Footer onSettingsPress={() => setIsSettingsVisible(true)} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>

      <ChatSessionsModal
        visible={isSessionsModalVisible}
        sessions={chatSessions}
        activeSessionId={activeSessionId}
        isLoading={isLoadingSessions}
        errorMessage={sessionsError}
        onClose={() => setIsSessionsModalVisible(false)}
        onRefresh={() => void fetchChatSessions(apiBaseUrl)}
        onSelectSession={(session) => void handleSelectSession(session)}
        onNewChat={handleNewChat}
      />

      <MemoriesModal
        visible={isMemoriesModalVisible}
        memories={memories}
        isLoading={isLoadingMemories}
        deletingMemoryId={deletingMemoryId}
        errorMessage={memoriesError}
        onClose={() => setIsMemoriesModalVisible(false)}
        onRefresh={() => void fetchMemories(apiBaseUrl)}
        onDeleteMemory={(memoryId) => void handleDeleteMemory(memoryId)}
      />

      <Modal
        visible={isSettingsVisible}
        transparent
        animationType="fade"
        onRequestClose={() => setIsSettingsVisible(false)}
      >
        <View style={styles.modalOverlay} accessibilityViewIsModal>
          <Pressable
            style={styles.modalBackdrop}
            onPress={() => setIsSettingsVisible(false)}
            accessibilityLabel="Close settings backdrop"
          />
          <ScrollView
            contentContainerStyle={styles.modalScrollContainer}
            showsVerticalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
          >
            <View style={styles.modalCard}>
              <View style={styles.modalHeader}>
                <Text style={styles.modalTitle}>NIRA Settings</Text>
                <Text style={styles.modalSubtitle}>
                  Natural Interaction and Reasoning Assistant
                </Text>
              </View>

              <View style={styles.modalInfoBlock}>
                <View style={styles.modalRow}>
                  <Text style={styles.modalRowLabel}>Backend Connection</Text>
                  <Text
                    style={[
                      styles.modalStateBadge,
                      !isOnline && styles.modalStateBadgeOffline,
                    ]}
                  >
                    {isSyncing
                      ? 'SYNCING...'
                      : isOnline
                        ? 'CONNECTED'
                        : 'OFFLINE'}
                  </Text>
                </View>
                <View style={styles.modalRow}>
                  <Text style={styles.modalRowLabel}>Service</Text>
                  <Text style={styles.modalRowValue}>
                    {backendHealth
                      ? `${backendHealth.app} v${backendHealth.version} (${backendHealth.environment})`
                      : 'Unavailable'}
                  </Text>
                </View>
                <View style={styles.modalRow}>
                  <Text style={styles.modalRowLabel}>Last State Update</Text>
                  <Text style={styles.modalRowValue}>
                    {formatUpdatedAt(assistantUpdatedAt)}
                  </Text>
                </View>
              </View>

              {backendStatusError && (
                <View style={styles.modalErrorBanner}>
                  <Text style={styles.modalErrorText}>
                    {backendStatusError}
                  </Text>
                </View>
              )}

              <View style={styles.modalControls}>
                <View style={styles.switchRow}>
                  <View style={styles.switchTextGroup}>
                    <Text style={styles.switchLabel}>
                      NIRA Assistant Active
                    </Text>
                    <Text style={styles.switchHint}>
                      Toggles /api/v1/assistant/activate &amp; deactivate
                    </Text>
                  </View>
                  <Switch
                    value={isAssistantActive}
                    disabled={!isOnline || isTogglingAssistant}
                    onValueChange={(nextValue) => {
                      void handleToggleAssistant(nextValue);
                    }}
                    trackColor={{
                      false: COLORS.borderSubtle,
                      true: COLORS.micInner,
                    }}
                    thumbColor={COLORS.textPrimary}
                    accessibilityLabel="Toggle NIRA assistant active state"
                  />
                </View>

                <View style={styles.switchRow}>
                  <View style={styles.switchTextGroup}>
                    <Text style={styles.switchLabel}>Simulate Error State</Text>
                    <Text style={styles.switchHint}>
                      Test error UI on next interaction
                    </Text>
                  </View>
                  <Switch
                    value={simulateError}
                    onValueChange={setSimulateError}
                    trackColor={{
                      false: COLORS.borderSubtle,
                      true: COLORS.micInnerError,
                    }}
                    thumbColor={COLORS.textPrimary}
                    accessibilityLabel="Toggle simulated error state"
                  />
                </View>

                <View style={styles.switchRow}>
                  <View style={styles.switchTextGroup}>
                    <Text style={styles.switchLabel}>Personal Memories</Text>
                    <Text style={styles.switchHint}>
                      View or delete facts remembered across chats
                    </Text>
                  </View>
                  <Pressable
                    onPress={handleOpenMemoriesModal}
                    accessibilityRole="button"
                    accessibilityLabel="Manage personal memories"
                    style={({ pressed }) => [
                      styles.secondaryButton,
                      pressed && styles.buttonPressed,
                    ]}
                  >
                    <Text style={styles.secondaryButtonText}>Manage</Text>
                  </Pressable>
                </View>

                <View style={styles.urlSection}>
                  <Text style={styles.switchLabel}>Backend Base URL</Text>
                  <Text style={styles.switchHint}>
                    Emulator: 10.0.2.2:8000 • Physical device: host LAN IP
                  </Text>
                  <TextInput
                    value={draftBaseUrl}
                    onChangeText={setDraftBaseUrl}
                    placeholder="http://127.0.0.1:8000"
                    placeholderTextColor={COLORS.textMuted}
                    autoCapitalize="none"
                    autoCorrect={false}
                    keyboardType="url"
                    style={styles.urlInput}
                    accessibilityLabel="Backend base URL"
                  />
                  <View style={styles.urlActions}>
                    <Pressable
                      onPress={handleApplyBaseUrl}
                      disabled={isSyncing}
                      accessibilityRole="button"
                      accessibilityLabel="Save and test backend URL"
                      style={({ pressed }) => [
                        styles.secondaryButton,
                        pressed && styles.buttonPressed,
                      ]}
                    >
                      <Text style={styles.secondaryButtonText}>
                        Save &amp; Sync
                      </Text>
                    </Pressable>
                    <Pressable
                      onPress={handleResetBaseUrl}
                      disabled={isSyncing}
                      accessibilityRole="button"
                      accessibilityLabel="Reset backend URL to default"
                      style={({ pressed }) => [
                        styles.ghostButton,
                        pressed && styles.buttonPressed,
                      ]}
                    >
                      <Text style={styles.ghostButtonText}>Default</Text>
                    </Pressable>
                    <Pressable
                      onPress={() => void refreshBackendConnection(apiBaseUrl)}
                      disabled={isSyncing}
                      accessibilityRole="button"
                      accessibilityLabel="Refresh backend connection"
                      style={({ pressed }) => [
                        styles.ghostButton,
                        pressed && styles.buttonPressed,
                      ]}
                    >
                      <Text style={styles.ghostButtonText}>Refresh</Text>
                    </Pressable>
                  </View>
                </View>
              </View>

              <Pressable
                onPress={() => setIsSettingsVisible(false)}
                accessibilityRole="button"
                accessibilityLabel="Close settings"
                style={({ pressed }) => [
                  styles.closeButton,
                  pressed && styles.buttonPressed,
                ]}
              >
                <Text style={styles.closeButtonText}>Close</Text>
              </Pressable>
            </View>
          </ScrollView>
        </View>
      </Modal>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  flex: {
    flex: 1,
  },

  safeArea: {
    flex: 1,
    backgroundColor: COLORS.background,
  },

  scrollContent: {
    flexGrow: 1,
    paddingHorizontal: 25,
  },

  backendPillRow: {
    alignItems: 'center',
    marginTop: 18,
  },

  backendPill: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 7,
  },

  backendPillActive: {
    backgroundColor: COLORS.onlineBadgeBg,
    borderColor: COLORS.onlineGreen,
  },

  backendPillOffline: {
    backgroundColor: COLORS.offlineBadgeBg,
    borderColor: COLORS.errorBorder,
  },

  pillSpinner: {
    marginRight: 8,
  },

  pillDot: {
    width: 7,
    height: 7,
    borderRadius: 4,
    marginRight: 8,
  },

  pillDotActive: {
    backgroundColor: COLORS.onlineGreen,
  },

  pillDotInactive: {
    backgroundColor: COLORS.textAccent,
  },

  pillDotOffline: {
    backgroundColor: COLORS.offlineText,
  },

  backendPillText: {
    color: COLORS.textSecondary,
    fontSize: 10,
    fontWeight: '700',
    letterSpacing: 1.1,
  },

  greetingSection: {
    marginTop: 32,
  },

  greetingSectionCompact: {
    marginTop: 20,
  },

  microphoneSection: {
    marginTop: 28,
  },

  microphoneSectionCompact: {
    marginTop: 20,
  },

  chatSection: {
    marginTop: 28,
    gap: 10,
  },

  chatHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },

  chatHeaderActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
  },

  chatActionText: {
    color: COLORS.textAccent,
    fontSize: 12,
    fontWeight: '600',
  },

  chatTitle: {
    color: COLORS.textAccent,
    fontSize: 10,
    fontWeight: 'bold',
    letterSpacing: 1.4,
  },

  newChatText: {
    color: COLORS.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },

  chatInputWrapper: {
    marginTop: 2,
  },

  errorBanner: {
    backgroundColor: COLORS.errorBg,
    borderWidth: 1,
    borderColor: COLORS.errorBorder,
    borderRadius: 14,
    padding: 12,
  },

  errorHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 6,
  },

  errorLabel: {
    color: COLORS.errorText,
    fontSize: 10,
    fontWeight: 'bold',
    letterSpacing: 1.2,
  },

  dismissText: {
    color: COLORS.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },

  errorText: {
    color: COLORS.errorText,
    fontSize: 13,
    lineHeight: 19,
  },

  errorActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginTop: 10,
  },

  retryButton: {
    backgroundColor: COLORS.micInnerError,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 10,
  },

  activateInlineButton: {
    backgroundColor: COLORS.micInner,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 10,
  },

  retryButtonText: {
    color: COLORS.textPrimary,
    fontSize: 12,
    fontWeight: '600',
  },

  suggestionSection: {
    marginTop: 24,
  },

  suggestionSectionCompact: {
    marginTop: 18,
  },

  footerSection: {
    marginTop: 'auto',
    paddingTop: 24,
    paddingBottom: 20,
  },

  modalOverlay: {
    flex: 1,
    justifyContent: 'center',
    paddingHorizontal: 20,
    paddingVertical: 24,
  },

  modalBackdrop: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: COLORS.modalBackdrop,
  },

  modalScrollContainer: {
    flexGrow: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },

  modalCard: {
    width: '100%',
    maxWidth: 400,
    backgroundColor: COLORS.surface,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 22,
  },

  modalHeader: {
    marginBottom: 18,
  },

  modalTitle: {
    color: COLORS.textPrimary,
    fontSize: 20,
    fontWeight: 'bold',
  },

  modalSubtitle: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: 4,
  },

  modalInfoBlock: {
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
  },

  modalRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 6,
    gap: 12,
  },

  modalRowLabel: {
    color: COLORS.textSecondary,
    fontSize: 13,
  },

  modalRowValue: {
    color: COLORS.textPrimary,
    fontSize: 12,
    fontWeight: '600',
    flexShrink: 1,
    textAlign: 'right',
  },

  modalStateBadge: {
    color: COLORS.onlineGreen,
    fontSize: 12,
    fontWeight: 'bold',
    letterSpacing: 0.8,
  },

  modalStateBadgeOffline: {
    color: COLORS.offlineText,
  },

  modalErrorBanner: {
    backgroundColor: COLORS.errorBg,
    borderWidth: 1,
    borderColor: COLORS.errorBorder,
    borderRadius: 12,
    padding: 10,
    marginBottom: 12,
  },

  modalErrorText: {
    color: COLORS.errorText,
    fontSize: 12,
    lineHeight: 17,
  },

  modalControls: {
    marginBottom: 20,
  },

  switchRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 8,
  },

  switchTextGroup: {
    flex: 1,
    paddingRight: 12,
  },

  switchLabel: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },

  switchHint: {
    color: COLORS.textMuted,
    fontSize: 12,
    marginTop: 2,
  },

  urlSection: {
    marginTop: 10,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: COLORS.borderSubtle,
  },

  urlInput: {
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 10,
    color: COLORS.textPrimary,
    fontSize: 13,
    paddingHorizontal: 12,
    paddingVertical: 9,
    marginTop: 10,
  },

  urlActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 10,
  },

  secondaryButton: {
    backgroundColor: COLORS.micMiddle,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },

  secondaryButtonText: {
    color: COLORS.textPrimary,
    fontSize: 12,
    fontWeight: '600',
  },

  ghostButton: {
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },

  ghostButtonText: {
    color: COLORS.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },

  closeButton: {
    backgroundColor: COLORS.micInner,
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
  },

  closeButtonText: {
    color: COLORS.textPrimary,
    fontSize: 15,
    fontWeight: '600',
  },

  buttonPressed: {
    opacity: 0.8,
  },
});
