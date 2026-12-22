import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { COLORS } from '../constants/colors';

export interface HeaderProps {
  title?: string;
  statusLabel?: string;
  isOnline?: boolean;
}

export const Header: React.FC<HeaderProps> = ({
  title = 'NIRA',
  statusLabel,
  isOnline = true,
}) => {
  const badgeText = statusLabel ?? (isOnline ? 'ONLINE' : 'OFFLINE');

  return (
    <View style={styles.header}>
      <Text style={styles.logo}>{title}</Text>
      <View
        style={[
          styles.onlineBadge,
          !isOnline && styles.offlineBadge,
        ]}
      >
        <View
          style={[
            styles.onlineDot,
            !isOnline && styles.offlineDot,
          ]}
        />
        <Text
          style={[
            styles.onlineText,
            !isOnline && styles.offlineText,
          ]}
        >
          {badgeText}
        </Text>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },

  logo: {
    color: COLORS.textPrimary,
    fontSize: 28,
    fontWeight: 'bold',
    letterSpacing: 3,
  },

  onlineBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.onlineBadgeBg,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 20,
  },

  offlineBadge: {
    backgroundColor: COLORS.offlineBadgeBg,
  },

  onlineDot: {
    width: 7,
    height: 7,
    borderRadius: 5,
    backgroundColor: COLORS.onlineGreen,
    marginRight: 7,
  },

  offlineDot: {
    backgroundColor: COLORS.offlineText,
  },

  onlineText: {
    color: COLORS.onlineGreen,
    fontSize: 10,
    fontWeight: 'bold',
  },

  offlineText: {
    color: COLORS.offlineText,
  },
});
