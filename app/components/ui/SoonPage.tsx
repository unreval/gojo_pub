import { useRouter } from 'expo-router';
import React from 'react';
import { Text, TouchableOpacity, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../../theme/ThemeProvider';
import { Placeholder } from './Placeholder';

/** 堆栈上的占位页：设计稿标题、一行「即将上线」，以及返回。 */
export function SoonPage({ title }: { title: string }) {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, type } = useTheme();
  return (
    <View style={{ flex: 1 }}>
      <Placeholder title={title} />
      <TouchableOpacity
        accessibilityRole="button"
        accessibilityLabel="返回"
        onPress={() => { if (router.canGoBack()) router.back(); else router.replace('/(tabs)'); }}
        style={{ position: 'absolute', top: insets.top + 8, left: 12, padding: 8 }}
      >
        <Text style={{ color: colors.accent, fontSize: type.body }}>返回</Text>
      </TouchableOpacity>
    </View>
  );
}
