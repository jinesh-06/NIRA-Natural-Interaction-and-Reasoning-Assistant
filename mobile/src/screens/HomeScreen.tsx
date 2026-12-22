import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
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
import { getDefaultApiBaseUrl, normalizeBaseUrl } from '../config/api';
import { COLORS } from '../constants/colors';
import {
  MOCK_VOICE_INTERACTIONS,
  QUICK_SUGGESTIONS,
} from '../constants/suggestions';
import {
  activateAssistant,
  deactivateAssistant,
  syncBackendState,
} from '../services/niraApi';
import { HealthResponse, NiraApiError } from '../types/api';
import { AssistantState } from '../types/assistant';

const PROCESSING_DELAY_MS = 900;
const RESPONDING_RESET_MS = 3500;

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

  const [activePrompt, setActivePrompt] = useState<string | null>(null);
  const [assistantReply, setAssistantReply] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [isSettingsVisible, setIsSettingsVisible] = useState(false);
  const [simulateError, setSimulateError] = useState(false);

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

  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const syncControllerRef = useRef<AbortController | null>(null);

  const clearScheduledTimers = useCallback(() => {
    timersRef.current.forEach((timerId) => clearTimeout(timerId));
    timersRef.current = [];
  }, []);

  const refreshBackendConnection = useCallback(
    async (targetBaseUrl: string): Promise<boolean> => {
      if (syncControllerRef.current) {
        syncControllerRef.current.abort();
      }
      const controller = new AbortController();
      syncControllerRef.current = controller;

      setIsSyncing(true);
      setBackendStatusError(null);

      try {
        const result = await syncBackendState({
          baseUrl: targetBaseUrl,
          signal: controller.signal,
        });
        setBackendHealth(result.health);
        setIsOnline(true);
        setIsAssistantActive(result.assistant.is_active);
        setAssistantUpdatedAt(result.assistant.updated_at);
        setBackendStatusError(null);
        return true;
      } catch (error) {
        if (error instanceof NiraApiError && error.code === 'ABORTED') {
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
          setIsSyncing(false);
        }
      }
    },
    []
  );

  useEffect(() => {
    void refreshBackendConnection(apiBaseUrl);
    return () => {
      clearScheduledTimers();
      if (syncControllerRef.current) {
        syncControllerRef.current.abort();
      }
    };
  }, [apiBaseUrl, clearScheduledTimers, refreshBackendConnection]);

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

        setIsOnline(true);
        setIsAssistantActive(updated.is_active);
        setAssistantUpdatedAt(updated.updated_at);
        if (updated.is_active && assistantState === 'error') {
          setErrorMessage(null);
          setAssistantState('idle');
        }
        return true;
      } catch (error) {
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
        setIsTogglingAssistant(false);
      }
    },
    [apiBaseUrl, assistantState, isTogglingAssistant]
  );

  const runMockInteraction = useCallback(
    (prompt: string, mockResponse: string) => {
      clearScheduledTimers();
      setActivePrompt(prompt);
      setAssistantReply(null);
      setErrorMessage(null);
      setAssistantState('processing');

      const id = setTimeout(() => {
        if (simulateError) {
          setAssistantState('error');
          setErrorMessage(
            'Simulated response error. Disable Simulate Error in Settings or dismiss to reset.'
          );
          return;
        }

        if (!isOnline) {
          setAssistantState('error');
          setErrorMessage(
            backendStatusError ??
              `NIRA backend is offline (${apiBaseUrl}). Start Uvicorn or verify Backend URL in Settings.`
          );
          return;
        }

        if (!isAssistantActive) {
          setAssistantState('error');
          setErrorMessage(
            'NIRA assistant is inactive on the backend. Activate NIRA below or in Settings to continue.'
          );
          return;
        }

        setAssistantState('responding');
        setAssistantReply(mockResponse);

        const resetId = setTimeout(() => {
          setAssistantState('idle');
        }, RESPONDING_RESET_MS);
        timersRef.current.push(resetId);
      }, PROCESSING_DELAY_MS);

      timersRef.current.push(id);
    },
    [
      apiBaseUrl,
      backendStatusError,
      clearScheduledTimers,
      isAssistantActive,
      isOnline,
      simulateError,
    ]
  );

  const handleMicrophonePress = () => {
    if (assistantState === 'idle') {
      clearScheduledTimers();
      setErrorMessage(null);
      setAssistantState('listening');
      return;
    }

    if (assistantState === 'listening') {
      const voiceSample = MOCK_VOICE_INTERACTIONS[voiceIndex];
      setVoiceIndex((prev) => (prev + 1) % MOCK_VOICE_INTERACTIONS.length);
      runMockInteraction(voiceSample.prompt, voiceSample.mockResponse);
      return;
    }

    if (assistantState === 'responding' || assistantState === 'error') {
      clearScheduledTimers();
      setErrorMessage(null);
      setAssistantState('idle');
    }
  };

  const handleSuggestionPress = () => {
    if (assistantState === 'processing') {
      return;
    }
    const selected = QUICK_SUGGESTIONS[suggestionIndex];
    setSuggestionIndex((prev) => (prev + 1) % QUICK_SUGGESTIONS.length);
    runMockInteraction(selected.prompt, selected.mockResponse);
  };

  const handleDismissPreview = () => {
    clearScheduledTimers();
    setActivePrompt(null);
    setAssistantReply(null);
    setErrorMessage(null);
    if (assistantState !== 'idle') {
      setAssistantState('idle');
    }
  };

  const handleRetryInteraction = async () => {
    if (!isOnline) {
      const reconnected = await refreshBackendConnection(apiBaseUrl);
      if (!reconnected) {
        return;
      }
    }

    if (!activePrompt) {
      handleDismissPreview();
      return;
    }
    const matchedSuggestion = QUICK_SUGGESTIONS.find(
      (item) => item.prompt === activePrompt
    );
    const matchedVoice = MOCK_VOICE_INTERACTIONS.find(
      (item) => item.prompt === activePrompt
    );
    const fallbackReply =
      matchedSuggestion?.mockResponse ??
      matchedVoice?.mockResponse ??
      'NIRA is ready to help whenever you are.';
    runMockInteraction(activePrompt, fallbackReply);
  };

  const handleApplyBaseUrl = () => {
    const normalized = normalizeBaseUrl(draftBaseUrl);
    if (!normalized) {
      setBackendStatusError('Backend URL cannot be empty.');
      return;
    }
    setDraftBaseUrl(normalized);
    if (normalized === apiBaseUrl) {
      void refreshBackendConnection(normalized);
    } else {
      setApiBaseUrl(normalized);
    }
  };

  const handleResetBaseUrl = () => {
    const defaultUrl = getDefaultApiBaseUrl();
    setDraftBaseUrl(defaultUrl);
    if (defaultUrl === apiBaseUrl) {
      void refreshBackendConnection(defaultUrl);
    } else {
      setApiBaseUrl(defaultUrl);
    }
  };

  const currentSuggestion = QUICK_SUGGESTIONS[suggestionIndex];
  const androidTopInset =
    Platform.OS === 'android' ? (RNStatusBar.currentHeight ?? 24) + 12 : 15;
  const showInteractionCard =
    activePrompt !== null || assistantReply !== null || errorMessage !== null;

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

        {showInteractionCard && (
          <View
            style={[
              styles.interactionCard,
              errorMessage !== null && styles.interactionCardError,
            ]}
            accessibilityLiveRegion="polite"
          >
            <View style={styles.interactionHeader}>
              <Text
                style={[
                  styles.interactionLabel,
                  errorMessage !== null && styles.interactionLabelError,
                ]}
              >
                {errorMessage !== null
                  ? 'ASSISTANT ERROR'
                  : assistantState === 'processing'
                    ? 'PROCESSING REQUEST'
                    : 'MOCK RESPONSE'}
              </Text>

              {assistantState !== 'processing' && (
                <Pressable
                  onPress={handleDismissPreview}
                  accessibilityRole="button"
                  accessibilityLabel="Dismiss response preview"
                  hitSlop={8}
                >
                  <Text style={styles.dismissText}>Dismiss</Text>
                </Pressable>
              )}
            </View>

            {activePrompt !== null && (
              <Text style={styles.promptPreview}>“{activePrompt}”</Text>
            )}

            {assistantState === 'processing' && (
              <Text style={styles.processingPreview}>
                Thinking through your request...
              </Text>
            )}

            {assistantReply !== null && (
              <Text style={styles.replyText}>{assistantReply}</Text>
            )}

            {errorMessage !== null && (
              <View style={styles.errorContainer}>
                <Text style={styles.errorText}>{errorMessage}</Text>
                <View style={styles.errorActions}>
                  <Pressable
                    onPress={() => void handleRetryInteraction()}
                    accessibilityRole="button"
                    accessibilityLabel="Try request again"
                    style={({ pressed }) => [
                      styles.retryButton,
                      pressed && styles.buttonPressed,
                    ]}
                  >
                    <Text style={styles.retryButtonText}>Try Again</Text>
                  </Pressable>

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
          </View>
        )}

        <View
          style={[
            styles.suggestionSection,
            isCompactScreen && styles.suggestionSectionCompact,
          ]}
        >
          <QuickSuggestion
            suggestion={currentSuggestion.prompt}
            onPress={handleSuggestionPress}
            disabled={assistantState === 'processing'}
          />
        </View>

        <View style={styles.footerSection}>
          <Footer onSettingsPress={() => setIsSettingsVisible(true)} />
        </View>
      </ScrollView>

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
                      Toggles /api/v1/assistant/activate &amp; deactivate (app
                      state only)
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
    marginTop: 48,
  },

  greetingSectionCompact: {
    marginTop: 24,
  },

  microphoneSection: {
    marginTop: 44,
  },

  microphoneSectionCompact: {
    marginTop: 28,
  },

  interactionCard: {
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 18,
    padding: 16,
    marginTop: 28,
  },

  interactionCardError: {
    backgroundColor: COLORS.errorBg,
    borderColor: COLORS.errorBorder,
  },

  interactionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },

  interactionLabel: {
    color: COLORS.textAccent,
    fontSize: 10,
    fontWeight: 'bold',
    letterSpacing: 1.4,
  },

  interactionLabelError: {
    color: COLORS.errorText,
  },

  dismissText: {
    color: COLORS.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },

  promptPreview: {
    color: COLORS.textSecondary,
    fontSize: 13,
    fontStyle: 'italic',
    marginTop: 8,
  },

  processingPreview: {
    color: COLORS.textMuted,
    fontSize: 14,
    marginTop: 10,
  },

  replyText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 20,
    marginTop: 10,
  },

  errorContainer: {
    marginTop: 10,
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
    marginTop: 12,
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
    marginTop: 48,
  },

  suggestionSectionCompact: {
    marginTop: 28,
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
