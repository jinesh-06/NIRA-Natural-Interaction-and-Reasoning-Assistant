import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { COLORS } from '../constants/colors';

export interface QuickSuggestionProps {
  label?: string;
  suggestion?: string;
  onPress?: (suggestion: string) => void;
  disabled?: boolean;
}

export const QuickSuggestion: React.FC<QuickSuggestionProps> = ({
  label = 'QUICK SUGGESTION',
  suggestion = 'What can you help me with?',
  onPress,
  disabled = false,
}) => {
  const content = (
    <>
      <Text style={styles.suggestionLabel}>{label}</Text>
      <Text style={styles.suggestionText}>{suggestion}</Text>
    </>
  );

  if (onPress) {
    return (
      <Pressable
        onPress={() => onPress(suggestion)}
        disabled={disabled}
        accessibilityRole="button"
        accessibilityLabel={`${label}: ${suggestion}`}
        accessibilityState={{ disabled }}
        style={({ pressed }) => [
          styles.suggestion,
          pressed && !disabled && styles.pressed,
          disabled && styles.disabled,
        ]}
      >
        {content}
      </Pressable>
    );
  }

  return <View style={styles.suggestion}>{content}</View>;
};

const styles = StyleSheet.create({
  suggestion: {
    backgroundColor: COLORS.surface,
    padding: 20,
    borderRadius: 18,
  },

  pressed: {
    opacity: 0.85,
    transform: [{ scale: 0.99 }],
  },

  disabled: {
    opacity: 0.6,
  },

  suggestionLabel: {
    color: COLORS.textAccent,
    fontSize: 10,
    letterSpacing: 1.5,
  },

  suggestionText: {
    color: COLORS.textPrimary,
    fontSize: 15,
    marginTop: 12,
  },
});
