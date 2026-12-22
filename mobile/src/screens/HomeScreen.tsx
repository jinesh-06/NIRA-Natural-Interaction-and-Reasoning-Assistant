import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Modal,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StatusBar as RNStatusBar,
  StyleSheet,
  Switch,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { Header } from '../components/Header';
import { Greeting } from '../components/Greeting';
import { MicrophoneButton } from '../components/MicrophoneButton';
import { QuickSuggestion } from '../components/QuickSuggestion';
import { Footer } from '../components/Footer';
import { COLORS } from '../constants/colors';
import {
  MOCK_VOICE_INTERACTIONS,
  QUICK_SUGGESTIONS,
} from '../constants/suggestions';
import { AssistantState } from '../types/assistant';

const PROCESSING_DELAY_MS = 900;
const RESPONDING_RESET_MS = 3500;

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
  const [isOnline, setIsOnline] = useState(true);
  const [simulateError, setSimulateError] = useState(false);

  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  const clearScheduledTimers = useCallback(() => {
    timersRef.current.forEach((timerId) => clearTimeout(timerId));
    timersRef.current = [];
  }, []);

  useEffect(() => {
    return () => {
      clearScheduledTimers();
    };
  }, [clearScheduledTimers]);

  const scheduleTimeout = useCallback(
    (callback: () => void, delayMs: number) => {
      const id = setTimeout(callback, delayMs);
      timersRef.current.push(id);
    },
    []
  );

  const runMockInteraction = useCallback(
    (prompt: string, mockResponse: string) => {
      clearScheduledTimers();
      setActivePrompt(prompt);
      setAssistantReply(null);
      setErrorMessage(null);
      setAssistantState('processing');

      scheduleTimeout(() => {
        if (simulateError || !isOnline) {
          setAssistantState('error');
          setErrorMessage(
            !isOnline
              ? 'NIRA is offline. Enable Online Status in Settings to receive responses.'
              : 'Simulated response error. Disable Simulate Error in Settings or dismiss to reset.'
          );
          return;
        }

        setAssistantState('responding');
        setAssistantReply(mockResponse);

        scheduleTimeout(() => {
          setAssistantState('idle');
        }, RESPONDING_RESET_MS);
      }, PROCESSING_DELAY_MS);
    },
    [clearScheduledTimers, isOnline, scheduleTimeout, simulateError]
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

  const handleRetryInteraction = () => {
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

  const currentSuggestion = QUICK_SUGGESTIONS[suggestionIndex];
  const androidTopInset =
    Platform.OS === 'android' ? (RNStatusBar.currentHeight ?? 24) + 12 : 15;
  const showInteractionCard =
    activePrompt !== null || assistantReply !== null || errorMessage !== null;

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
        <Header isOnline={isOnline} />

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
                <Pressable
                  onPress={handleRetryInteraction}
                  accessibilityRole="button"
                  accessibilityLabel="Try request again"
                  style={({ pressed }) => [
                    styles.retryButton,
                    pressed && styles.buttonPressed,
                  ]}
                >
                  <Text style={styles.retryButtonText}>Try Again</Text>
                </Pressable>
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
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>NIRA Settings</Text>
              <Text style={styles.modalSubtitle}>
                Natural Interaction and Reasoning Assistant
              </Text>
            </View>

            <View style={styles.modalInfoBlock}>
              <View style={styles.modalRow}>
                <Text style={styles.modalRowLabel}>Assistant Mode</Text>
                <Text style={styles.modalRowValue}>Local Mock UI</Text>
              </View>
              <View style={styles.modalRow}>
                <Text style={styles.modalRowLabel}>Current UI State</Text>
                <Text style={styles.modalStateBadge}>
                  {assistantState.toUpperCase()}
                </Text>
              </View>
            </View>

            <View style={styles.modalControls}>
              <View style={styles.switchRow}>
                <View style={styles.switchTextGroup}>
                  <Text style={styles.switchLabel}>Online Status</Text>
                  <Text style={styles.switchHint}>
                    Toggle header status indicator
                  </Text>
                </View>
                <Switch
                  value={isOnline}
                  onValueChange={setIsOnline}
                  trackColor={{
                    false: COLORS.borderSubtle,
                    true: COLORS.micInner,
                  }}
                  thumbColor={COLORS.textPrimary}
                  accessibilityLabel="Toggle online status"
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

  greetingSection: {
    marginTop: 75,
  },

  greetingSectionCompact: {
    marginTop: 32,
  },

  microphoneSection: {
    marginTop: 55,
  },

  microphoneSectionCompact: {
    marginTop: 32,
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

  retryButton: {
    alignSelf: 'flex-start',
    marginTop: 12,
    backgroundColor: COLORS.micInnerError,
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
    marginTop: 55,
  },

  suggestionSectionCompact: {
    marginTop: 30,
  },

  footerSection: {
    marginTop: 'auto',
    paddingTop: 24,
    paddingBottom: 20,
  },

  modalOverlay: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 24,
  },

  modalBackdrop: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: COLORS.modalBackdrop,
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
    marginBottom: 16,
  },

  modalRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 6,
  },

  modalRowLabel: {
    color: COLORS.textSecondary,
    fontSize: 13,
  },

  modalRowValue: {
    color: COLORS.textPrimary,
    fontSize: 13,
    fontWeight: '600',
  },

  modalStateBadge: {
    color: COLORS.onlineGreen,
    fontSize: 12,
    fontWeight: 'bold',
    letterSpacing: 0.8,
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
