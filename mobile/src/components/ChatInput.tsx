import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { COLORS } from '../constants/colors';

export interface ChatInputProps {
  value: string;
  onChangeText: (text: string) => void;
  onSend: () => void;
  disabled?: boolean;
  isSending?: boolean;
  placeholder?: string;
  maxLength?: number;
}

export const ChatInput: React.FC<ChatInputProps> = ({
  value,
  onChangeText,
  onSend,
  disabled = false,
  isSending = false,
  placeholder = 'Message NIRA...',
  maxLength = 2000,
}) => {
  const canSend = value.trim().length > 0 && !disabled && !isSending;

  const handleSend = () => {
    if (!canSend) {
      return;
    }
    onSend();
  };

  return (
    <View style={styles.container}>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={COLORS.textMuted}
        multiline
        maxLength={maxLength}
        editable={!disabled && !isSending}
        returnKeyType="send"
        onSubmitEditing={handleSend}
        blurOnSubmit={false}
        style={[
          styles.input,
          (disabled || isSending) && styles.inputDisabled,
        ]}
        accessibilityLabel="Chat message input"
        accessibilityHint="Enter a message to send to NIRA"
      />
      <Pressable
        onPress={handleSend}
        disabled={!canSend}
        accessibilityRole="button"
        accessibilityLabel={isSending ? 'Sending message' : 'Send message'}
        accessibilityState={{ disabled: !canSend, busy: isSending }}
        style={({ pressed }) => [
          styles.sendButton,
          !canSend && styles.sendButtonDisabled,
          pressed && canSend && styles.sendButtonPressed,
        ]}
      >
        {isSending ? (
          <ActivityIndicator size="small" color={COLORS.textPrimary} />
        ) : (
          <Text style={styles.sendButtonText}>Send</Text>
        )}
      </Pressable>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    borderRadius: 16,
    paddingHorizontal: 12,
    paddingVertical: 8,
    gap: 10,
  },

  input: {
    flex: 1,
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 20,
    minHeight: 38,
    maxHeight: 112,
    paddingTop: 8,
    paddingBottom: 8,
    textAlignVertical: 'center',
  },

  inputDisabled: {
    opacity: 0.6,
  },

  sendButton: {
    backgroundColor: COLORS.micInner,
    borderRadius: 12,
    paddingHorizontal: 16,
    minHeight: 38,
    alignItems: 'center',
    justifyContent: 'center',
  },

  sendButtonDisabled: {
    backgroundColor: COLORS.borderSubtle,
    opacity: 0.65,
  },

  sendButtonPressed: {
    opacity: 0.8,
  },

  sendButtonText: {
    color: COLORS.textPrimary,
    fontSize: 13,
    fontWeight: '600',
  },
});
