import React from 'react';
import { View, Text, Pressable, StyleSheet } from 'react-native';
import { COLORS } from '../constants/colors';

export interface FooterProps {
  tagline?: string;
  onSettingsPress?: () => void;
}

export const Footer: React.FC<FooterProps> = ({
  tagline = 'Your intelligent companion',
  onSettingsPress,
}) => {
  return (
    <View style={styles.footer}>
      <Text style={styles.footerText}>{tagline}</Text>
      {onSettingsPress ? (
        <Pressable
          onPress={onSettingsPress}
          accessibilityRole="button"
          accessibilityLabel="Open settings"
          hitSlop={10}
          style={({ pressed }) => [
            styles.settingsButton,
            pressed && styles.settingsPressed,
          ]}
        >
          <Text style={styles.settings}>⚙</Text>
        </Pressable>
      ) : (
        <Text style={styles.settings}>⚙</Text>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  footer: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },

  footerText: {
    color: COLORS.textMuted,
    fontSize: 11,
  },

  settingsButton: {
    padding: 4,
  },

  settingsPressed: {
    opacity: 0.7,
    transform: [{ scale: 0.94 }],
  },

  settings: {
    color: COLORS.textAccent,
    fontSize: 24,
  },
});
