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
import { UserMemoryResponse } from '../types/api';

export interface MemoriesModalProps {
  visible: boolean;
  memories: UserMemoryResponse[];
  isLoading: boolean;
  deletingMemoryId: string | null;
  errorMessage: string | null;
  onClose: () => void;
  onRefresh: () => void;
  onDeleteMemory: (memoryId: string) => void;
}

function formatMemoryKey(rawKey: string): string {
  return rawKey
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

function formatUpdatedDate(isoTimestamp: string): string {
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

export const MemoriesModal: React.FC<MemoriesModalProps> = ({
  visible,
  memories,
  isLoading,
  deletingMemoryId,
  errorMessage,
  onClose,
  onRefresh,
  onDeleteMemory,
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
          accessibilityLabel="Close personal memories backdrop"
        />

        <View style={styles.card}>
          <View style={styles.header}>
            <Text style={styles.title}>Personal Memories</Text>
            <Text style={styles.subtitle}>
              Facts NIRA remembers across your conversations
            </Text>
          </View>

          <View style={styles.actionRow}>
            <Pressable
              onPress={onRefresh}
              disabled={isLoading}
              accessibilityRole="button"
              accessibilityLabel="Refresh personal memories"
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
                accessibilityLabel="Retry loading personal memories"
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
              <Text style={styles.stateText}>Loading memories...</Text>
            </View>
          ) : memories.length === 0 ? (
            <View style={styles.stateContainer}>
              <Text style={styles.emptyTitle}>No saved memories yet</Text>
              <Text style={styles.stateText}>
                Share personal preferences or facts like your name or location
                in chat to let NIRA remember them.
              </Text>
            </View>
          ) : (
            <ScrollView
              style={styles.list}
              contentContainerStyle={styles.listContent}
              showsVerticalScrollIndicator={false}
            >
              {memories.map((memory) => {
                const isDeleting = deletingMemoryId === memory.id;
                return (
                  <View key={memory.id} style={styles.memoryRow}>
                    <View style={styles.memoryTextGroup}>
                      <View style={styles.memoryTopRow}>
                        <Text style={styles.memoryKey}>
                          {formatMemoryKey(memory.memory_key)}
                        </Text>
                        <View style={styles.categoryBadge}>
                          <Text style={styles.categoryBadgeText}>
                            {memory.category.toUpperCase()}
                          </Text>
                        </View>
                      </View>
                      <Text style={styles.memoryValue}>
                        {memory.memory_value}
                      </Text>
                      <Text style={styles.memoryMeta}>
                        Updated {formatUpdatedDate(memory.updated_at)}
                      </Text>
                    </View>

                    <Pressable
                      onPress={() => onDeleteMemory(memory.id)}
                      disabled={isDeleting || deletingMemoryId !== null}
                      accessibilityRole="button"
                      accessibilityLabel={`Delete memory ${formatMemoryKey(memory.memory_key)}`}
                      style={({ pressed }) => [
                        styles.deleteButton,
                        isDeleting && styles.disabled,
                        pressed && !isDeleting && styles.pressed,
                      ]}
                    >
                      {isDeleting ? (
                        <ActivityIndicator
                          size="small"
                          color={COLORS.errorText}
                        />
                      ) : (
                        <Text style={styles.deleteButtonText}>Delete</Text>
                      )}
                    </Pressable>
                  </View>
                );
              })}
            </ScrollView>
          )}

          <Pressable
            onPress={onClose}
            accessibilityRole="button"
            accessibilityLabel="Close personal memories"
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
    marginBottom: 14,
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
    lineHeight: 19,
  },

  list: {
    maxHeight: 320,
    marginBottom: 14,
  },

  listContent: {
    gap: 8,
  },

  memoryRow: {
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

  memoryTextGroup: {
    flex: 1,
  },

  memoryTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 4,
    flexWrap: 'wrap',
  },

  memoryKey: {
    color: COLORS.textAccent,
    fontSize: 12,
    fontWeight: '700',
  },

  categoryBadge: {
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 999,
    paddingHorizontal: 7,
    paddingVertical: 2,
  },

  categoryBadgeText: {
    color: COLORS.textMuted,
    fontSize: 9,
    fontWeight: '700',
    letterSpacing: 0.6,
  },

  memoryValue: {
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 19,
  },

  memoryMeta: {
    color: COLORS.textMuted,
    fontSize: 10,
    marginTop: 4,
  },

  deleteButton: {
    backgroundColor: COLORS.errorBg,
    borderWidth: 1,
    borderColor: COLORS.errorBorder,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 7,
    minWidth: 58,
    alignItems: 'center',
    justifyContent: 'center',
  },

  deleteButtonText: {
    color: COLORS.errorText,
    fontSize: 11,
    fontWeight: '600',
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
