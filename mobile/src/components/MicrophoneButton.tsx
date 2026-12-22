import React, { useEffect, useRef } from 'react';
import {
  Animated,
  Pressable,
  StyleSheet,
  Text,
  View,
  ViewStyle,
} from 'react-native';
import { COLORS } from '../constants/colors';
import { AssistantState, AssistantStateCopy } from '../types/assistant';

export interface MicrophoneButtonProps {
  state: AssistantState;
  onPress: () => void;
  accessibilityLabel?: string;
}

const STATE_COPY: Record<AssistantState, AssistantStateCopy> = {
  idle: {
    actionLabel: 'Tap to talk',
    statusMessage: 'NIRA is ready to listen',
  },
  listening: {
    actionLabel: 'Listening...',
    statusMessage: 'NIRA is ready for your voice',
  },
  processing: {
    actionLabel: 'Thinking...',
    statusMessage: 'NIRA is processing your request',
  },
  responding: {
    actionLabel: 'Responding...',
    statusMessage: 'NIRA has a response ready',
  },
  error: {
    actionLabel: 'Something went wrong',
    statusMessage: 'Tap to reset and try again',
  },
};

const STATE_CIRCLE_STYLES: Record<
  AssistantState,
  { outer: ViewStyle; middle: ViewStyle; inner: ViewStyle }
> = {
  idle: {
    outer: { backgroundColor: COLORS.micOuter },
    middle: { backgroundColor: COLORS.micMiddle },
    inner: { backgroundColor: COLORS.micInner },
  },
  listening: {
    outer: {
      backgroundColor: COLORS.micOuterListening,
      borderWidth: 1.5,
      borderColor: COLORS.micInner,
    },
    middle: { backgroundColor: COLORS.micMiddleListening },
    inner: { backgroundColor: COLORS.micInnerListening },
  },
  processing: {
    outer: {
      backgroundColor: COLORS.micOuterProcessing,
      borderWidth: 1.5,
      borderColor: COLORS.textAccent,
    },
    middle: { backgroundColor: COLORS.micMiddleProcessing },
    inner: { backgroundColor: COLORS.micInnerProcessing },
  },
  responding: {
    outer: {
      backgroundColor: COLORS.micOuterResponding,
      borderWidth: 1.5,
      borderColor: COLORS.onlineGreen,
    },
    middle: { backgroundColor: COLORS.micMiddleResponding },
    inner: { backgroundColor: COLORS.micInnerResponding },
  },
  error: {
    outer: {
      backgroundColor: COLORS.micOuterError,
      borderWidth: 1.5,
      borderColor: COLORS.errorBorder,
    },
    middle: { backgroundColor: COLORS.micMiddleError },
    inner: { backgroundColor: COLORS.micInnerError },
  },
};

export const MicrophoneButton: React.FC<MicrophoneButtonProps> = ({
  state,
  onPress,
  accessibilityLabel,
}) => {
  const isListening = state === 'listening';
  const isBusy = state === 'listening' || state === 'processing';
  const copy = STATE_COPY[state];
  const circleColors = STATE_CIRCLE_STYLES[state];

  const pulseAnim = useRef(new Animated.Value(1)).current;
  const loopRef = useRef<Animated.CompositeAnimation | null>(null);

  useEffect(() => {
    if (loopRef.current) {
      loopRef.current.stop();
      loopRef.current = null;
    }

    if (isListening) {
      pulseAnim.setValue(1);
      const pulseLoop = Animated.loop(
        Animated.sequence([
          Animated.timing(pulseAnim, {
            toValue: 1.07,
            duration: 850,
            useNativeDriver: true,
          }),
          Animated.timing(pulseAnim, {
            toValue: 1,
            duration: 850,
            useNativeDriver: true,
          }),
        ])
      );
      loopRef.current = pulseLoop;
      pulseLoop.start();
    } else {
      pulseAnim.stopAnimation();
      pulseAnim.setValue(1);
    }

    return () => {
      if (loopRef.current) {
        loopRef.current.stop();
        loopRef.current = null;
      }
      pulseAnim.stopAnimation();
    };
  }, [isListening, pulseAnim]);

  return (
    <View style={styles.voiceSection}>
      <Pressable
        onPress={onPress}
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel ?? copy.actionLabel}
        accessibilityState={{ busy: isBusy }}
        style={({ pressed }) => [pressed && styles.pressed]}
      >
        <Animated.View
          style={[
            styles.outerCircle,
            circleColors.outer,
            { transform: [{ scale: pulseAnim }] },
          ]}
        >
          <View style={[styles.middleCircle, circleColors.middle]}>
            <View style={[styles.innerCircle, circleColors.inner]}>
              <Text style={styles.micIcon}>🎙️</Text>
            </View>
          </View>
        </Animated.View>
      </Pressable>

      <Text style={styles.tapText}>{copy.actionLabel}</Text>
      <Text
        style={[
          styles.statusText,
          state === 'error' && styles.errorStatusText,
        ]}
      >
        {copy.statusMessage}
      </Text>
    </View>
  );
};

const styles = StyleSheet.create({
  voiceSection: {
    alignItems: 'center',
  },

  outerCircle: {
    width: 190,
    height: 190,
    borderRadius: 100,
    backgroundColor: COLORS.micOuter,
    alignItems: 'center',
    justifyContent: 'center',
  },

  middleCircle: {
    width: 150,
    height: 150,
    borderRadius: 80,
    backgroundColor: COLORS.micMiddle,
    alignItems: 'center',
    justifyContent: 'center',
  },

  innerCircle: {
    width: 105,
    height: 105,
    borderRadius: 55,
    backgroundColor: COLORS.micInner,
    alignItems: 'center',
    justifyContent: 'center',
  },

  micIcon: {
    fontSize: 42,
  },

  pressed: {
    opacity: 0.75,
    transform: [{ scale: 0.96 }],
  },

  tapText: {
    color: COLORS.textPrimary,
    fontSize: 21,
    fontWeight: '600',
    marginTop: 25,
  },

  statusText: {
    color: COLORS.textSubtle,
    fontSize: 12,
    marginTop: 9,
  },

  errorStatusText: {
    color: COLORS.errorText,
  },
});
