import React, { ComponentRef, useEffect, useRef } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { COLORS } from '../constants/colors';
import { ChatMessageResponse } from '../types/api';

export interface ChatResponseMeta {
  provider?: string | null;
  model?: string | null;
  latencyMs?: number | null;
}

export interface ChatMessageListProps {
  messages: ChatMessageResponse[];
  isLoading?: boolean;
  loadingText?: string;
  emptyTitle?: string;
  emptyMessage?: string;
  lastResponseMeta?: ChatResponseMeta | null;
  maxHeight?: number;
}

function formatMessageTime(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return '';
  }
  return parsed.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatLatency(latencyMs: number | null | undefined): string | null {
  if (latencyMs === null || latencyMs === undefined || !Number.isFinite(latencyMs)) {
    return null;
  }
  if (latencyMs >= 1000) {
    return `${(latencyMs / 1000).toFixed(1)}s`;
  }
  return `${Math.round(latencyMs)}ms`;
}

function formatMetaLabel(meta: ChatResponseMeta): string | null {
  const parts: string[] = [];
  if (meta.model && meta.model.trim().length > 0) {
    parts.push(meta.model.trim());
  } else if (meta.provider && meta.provider.trim().length > 0) {
    parts.push(meta.provider.trim());
  }
  const latency = formatLatency(meta.latencyMs);
  if (latency) {
    parts.push(latency);
  }
  return parts.length > 0 ? parts.join(' • ') : null;
}

export const ChatMessageList: React.FC<ChatMessageListProps> = ({
  messages,
  isLoading = false,
  loadingText = 'NIRA is thinking...',
  emptyTitle = 'Start a conversation',
  emptyMessage = 'Send a message or tap a quick suggestion to chat with NIRA.',
  lastResponseMeta = null,
  maxHeight,
}) => {
  const scrollViewRef = useRef<ComponentRef<typeof ScrollView> | null>(null);

  const visibleMessages = messages.filter((msg) => msg.role !== 'system');
  const lastAssistantId = [...visibleMessages]
    .reverse()
    .find((msg) => msg.role === 'assistant')?.id;
  const metaLabel = lastResponseMeta ? formatMetaLabel(lastResponseMeta) : null;

  useEffect(() => {
    if (visibleMessages.length > 0 || isLoading) {
      const id = setTimeout(() => {
        scrollViewRef.current?.scrollToEnd({ animated: true });
      }, 60);
      return () => clearTimeout(id);
    }
    return undefined;
  }, [visibleMessages.length, isLoading]);

  if (visibleMessages.length === 0 && !isLoading) {
    return (
      <View
        style={[styles.emptyContainer, maxHeight !== undefined && { maxHeight }]}
        accessibilityRole="text"
      >
        <Text style={styles.emptyTitle}>{emptyTitle}</Text>
        <Text style={styles.emptyMessage}>{emptyMessage}</Text>
      </View>
    );
  }

  return (
    <ScrollView
      ref={scrollViewRef}
      style={[styles.scrollContainer, maxHeight !== undefined && { maxHeight }]}
      contentContainerStyle={styles.contentContainer}
      showsVerticalScrollIndicator={false}
      nestedScrollEnabled
      keyboardShouldPersistTaps="handled"
      onContentSizeChange={() => {
        scrollViewRef.current?.scrollToEnd({ animated: true });
      }}
      accessibilityLabel="Chat conversation messages"
    >
      {visibleMessages.map((message) => {
        const isUser = message.role === 'user';
        const formattedTime = formatMessageTime(message.created_at);
        const showMeta =
          !isUser && message.id === lastAssistantId && metaLabel !== null;

        return (
          <View
            key={message.id}
            style={[
              styles.messageRow,
              isUser ? styles.userRow : styles.assistantRow,
            ]}
          >
            <View
              style={[
                styles.bubble,
                isUser ? styles.userBubble : styles.assistantBubble,
              ]}
              accessibilityLabel={`${isUser ? 'You' : 'NIRA'}: ${message.content}`}
            >
              <View style={styles.bubbleHeader}>
                <Text
                  style={[
                    styles.roleLabel,
                    isUser ? styles.userRoleLabel : styles.assistantRoleLabel,
                  ]}
                >
                  {isUser ? 'YOU' : 'NIRA'}
                </Text>
                {formattedTime.length > 0 && (
                  <Text style={styles.timestampText}>{formattedTime}</Text>
                )}
              </View>

              <Text style={styles.messageText}>{message.content}</Text>

              {showMeta && (
                <Text style={styles.metaText}>{metaLabel}</Text>
              )}
            </View>
          </View>
        );
      })}

      {isLoading && (
        <View
          style={[styles.messageRow, styles.assistantRow]}
          accessibilityLiveRegion="polite"
          accessibilityLabel={loadingText}
        >
          <View style={[styles.bubble, styles.assistantBubble, styles.loadingBubble]}>
            <ActivityIndicator size="small" color={COLORS.textAccent} />
            <Text style={styles.loadingText}>{loadingText}</Text>
          </View>
        </View>
      )}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  scrollContainer: {
    width: '100%',
  },

  contentContainer: {
    paddingVertical: 6,
    gap: 10,
  },

  emptyContainer: {
    width: '100%',
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 16,
    paddingHorizontal: 18,
    paddingVertical: 20,
    alignItems: 'center',
  },

  emptyTitle: {
    color: COLORS.textPrimary,
    fontSize: 15,
    fontWeight: '600',
  },

  emptyMessage: {
    color: COLORS.textSecondary,
    fontSize: 13,
    lineHeight: 19,
    textAlign: 'center',
    marginTop: 6,
  },

  messageRow: {
    width: '100%',
    flexDirection: 'row',
  },

  userRow: {
    justifyContent: 'flex-end',
  },

  assistantRow: {
    justifyContent: 'flex-start',
  },

  bubble: {
    maxWidth: '86%',
    borderRadius: 16,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderWidth: 1,
  },

  userBubble: {
    backgroundColor: COLORS.micMiddle,
    borderColor: COLORS.micInner,
    borderBottomRightRadius: 6,
  },

  assistantBubble: {
    backgroundColor: COLORS.surfaceElevated,
    borderColor: COLORS.borderSubtle,
    borderBottomLeftRadius: 6,
  },

  bubbleHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 12,
    marginBottom: 4,
  },

  roleLabel: {
    fontSize: 10,
    fontWeight: '700',
    letterSpacing: 1.1,
  },

  userRoleLabel: {
    color: COLORS.textPrimary,
    opacity: 0.85,
  },

  assistantRoleLabel: {
    color: COLORS.textAccent,
  },

  timestampText: {
    color: COLORS.textMuted,
    fontSize: 10,
  },

  messageText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 20,
  },

  metaText: {
    color: COLORS.textMuted,
    fontSize: 10,
    marginTop: 6,
  },

  loadingBubble: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingVertical: 12,
  },

  loadingText: {
    color: COLORS.textSecondary,
    fontSize: 13,
  },
});
