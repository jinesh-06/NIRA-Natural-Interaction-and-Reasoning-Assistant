import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { COLORS } from '../constants/colors';

export interface GreetingProps {
  subtitle?: string;
  heading?: string;
  description?: string;
}

export const Greeting: React.FC<GreetingProps> = ({
  subtitle = 'YOUR PERSONAL AI ASSISTANT',
  heading = 'Hello, there.',
  description = 'How can I help you today?',
}) => {
  return (
    <View style={styles.welcome}>
      <Text style={styles.subtitle}>{subtitle}</Text>
      <Text style={styles.heading}>{heading}</Text>
      <Text style={styles.description}>{description}</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  welcome: {
    alignItems: 'center',
  },

  subtitle: {
    color: COLORS.textMuted,
    fontSize: 10,
    letterSpacing: 2,
  },

  heading: {
    color: COLORS.textPrimary,
    fontSize: 34,
    fontWeight: 'bold',
    marginTop: 15,
  },

  description: {
    color: COLORS.textSecondary,
    fontSize: 15,
    marginTop: 10,
  },
});

