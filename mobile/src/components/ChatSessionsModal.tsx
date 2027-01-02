import React from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { COLORS } from '../constants/colors';
import { ChatSessionResponse } from '../types/api';

export interface ChatSessionsModalProps {
  visible: boolean;
  sessions: ChatSessionResponse[];
  activeSessionId: string | null;
  isLoading: boolean;
  errorMessage: string | null;
  onClose: () => void;
  onRefresh: () => void;
  onSelectSession: (session: ChatSessionResponse) => void;
  onNewChat: () => void;
}

function formatSessionTimestamp(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return isoTimestamp;
  }
  return parsed.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const ChatSessionsModal: React.FC<ChatSessionsModalProps> = ({
  visible,
  sessions,
  activeSessionId,
  isLoading,
  errorMessage,
  onClose,
  onRefresh,
  onSelectSession,
  onNewChat,
}) => {
  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      onRequestClose={onClose}
    >
      <View style={styles.overlay} accessibilityViewIsModal>
        <Pressable
          style={styles.backdrop}
          onPress={onClose}
          accessibilityLabel="Close conversation history backdrop"
        />

        <View style={styles.card}>
          <View style={styles.header}>
            <View style={styles.headerText}>
              <Text style={styles.title}>Conversations</Text>
              <Text style={styles.subtitle}>
                Select a previous chat or start a new one
              </Text>
            </View>
          </View>

          <View style={styles.actionRow}>
            <Pressable
              onPress={onNewChat}
              accessibilityRole="button"
              accessibilityLabel="Start a new chat"
              style={({ pressed }) => [
                styles.primaryAction,
                pressed && styles.pressed,
              ]}
            >
              <Text style={styles.primaryActionText}>+ New Chat</Text>
            </Pressable>

            <Pressable
              onPress={onRefresh}
              disabled={isLoading}
              accessibilityRole="button"
              accessibilityLabel="Refresh conversation list"
              style={({ pressed }) => [
                styles.secondaryAction,
                isLoading && styles.disabled,
                pressed && !isLoading && styles.pressed,
              ]}
            >
              <Text style={styles.secondaryActionText}>Refresh</Text>
            </Pressable>
          </View>

          {errorMessage !== null && (
            <View style={styles.errorBanner} accessibilityLiveRegion="polite">
              <Text style={styles.errorText}>{errorMessage}</Text>
              <Pressable
                onPress={onRefresh}
                disabled={isLoading}
                accessibilityRole="button"
                accessibilityLabel="Retry loading conversations"
                style={({ pressed }) => [
                  styles.retryButton,
                  pressed && styles.pressed,
                ]}
              >
                <Text style={styles.retryButtonText}>Retry</Text>
              </Pressable>
            </View>
          )}

          {isLoading ? (
            <View style={styles.stateContainer}>
              <ActivityIndicator size="small" color={COLORS.textAccent} />
              <Text style={styles.stateText}>Loading conversations...</Text>
            </View>
          ) : sessions.length === 0 ? (
            <View style={styles.stateContainer}>
              <Text style={styles.emptyTitle}>No conversations yet</Text>
              <Text style={styles.stateText}>
                Send a message to create your first chat session.
              </Text>
            </View>
          ) : (
            <ScrollView
              style={styles.list}
              contentContainerStyle={styles.listContent}
              showsVerticalScrollIndicator={false}
            >
              {sessions.map((session) => {
                const isActive = session.id === activeSessionId;
                return (
                  <Pressable
                    key={session.id}
                    onPress={() => onSelectSession(session)}
                    accessibilityRole="button"
                    accessibilityLabel={`Open conversation ${session.title}`}
                    accessibilityState={{ selected: isActive }}
                    style={({ pressed }) => [
                      styles.sessionRow,
                      isActive && styles.sessionRowActive,
                      pressed && styles.pressed,
                    ]}
                  >
                    <View style={styles.sessionText}>
                      <Text style={styles.sessionTitle} numberOfLines={1}>
                        {session.title}
                      </Text>
                      <Text style={styles.sessionMeta}>
                        Updated {formatSessionTimestamp(session.updated_at)}
                      </Text>
                    </View>
                    {isActive && (
                      <View style={styles.activeBadge}>
                        <Text style={styles.activeBadgeText}>ACTIVE</Text>
                      </View>
                    )}
                  </Pressable>
                );
              })}
            </ScrollView>
          )}

          <Pressable
            onPress={onClose}
            accessibilityRole="button"
            accessibilityLabel="Close conversations"
            style={({ pressed }) => [
              styles.closeButton,
              pressed && styles.pressed,
            ]}
          >
            <Text style={styles.closeButtonText}>Close</Text>
          </Pressable>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingVertical: 28,
  },

  backdrop: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: COLORS.modalBackdrop,
  },

  card: {
    width: '100%',
    maxWidth: 420,
    maxHeight: '85%',
    backgroundColor: COLORS.surface,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 20,
  },

  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 14,
  },

  headerText: {
    flex: 1,
  },

  title: {
    color: COLORS.textPrimary,
    fontSize: 20,
    fontWeight: 'bold',
  },

  subtitle: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: 4,
  },

  actionRow: {
    flexDirection: 'row',
    gap: 10,
    marginBottom: 14,
  },

  primaryAction: {
    backgroundColor: COLORS.micInner,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 9,
  },

  primaryActionText: {
    color: COLORS.textPrimary,
    fontSize: 12,
    fontWeight: '600',
  },

  secondaryAction: {
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 9,
  },

  secondaryActionText: {
    color: COLORS.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },

  errorBanner: {
    backgroundColor: COLORS.errorBg,
    borderWidth: 1,
    borderColor: COLORS.errorBorder,
    borderRadius: 12,
    padding: 12,
    marginBottom: 12,
  },

  errorText: {
    color: COLORS.errorText,
    fontSize: 12,
    lineHeight: 17,
  },

  retryButton: {
    alignSelf: 'flex-start',
    backgroundColor: COLORS.micInnerError,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 6,
    marginTop: 8,
  },

  retryButtonText: {
    color: COLORS.textPrimary,
    fontSize: 12,
    fontWeight: '600',
  },

  stateContainer: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 28,
    gap: 8,
  },

  emptyTitle: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },

  stateText: {
    color: COLORS.textSecondary,
    fontSize: 13,
    textAlign: 'center',
  },

  list: {
    maxHeight: 320,
    marginBottom: 14,
  },

  listContent: {
    gap: 8,
  },

  sessionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 12,
    gap: 10,
  },

  sessionRowActive: {
    borderColor: COLORS.micInner,
    backgroundColor: COLORS.micOuterListening,
  },

  sessionText: {
    flex: 1,
  },

  sessionTitle: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },

  sessionMeta: {
    color: COLORS.textMuted,
    fontSize: 11,
    marginTop: 3,
  },

  activeBadge: {
    backgroundColor: COLORS.onlineBadgeBg,
    borderRadius: 999,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },

  activeBadgeText: {
    color: COLORS.onlineGreen,
    fontSize: 9,
    fontWeight: '700',
    letterSpacing: 0.8,
  },

  closeButton: {
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
    marginTop: 4,
  },

  closeButtonText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },

  disabled: {
    opacity: 0.6,
  },

  pressed: {
    opacity: 0.8,
  },
});
