import { Ionicons } from '@expo/vector-icons';
import type { BottomTabBarProps } from '@react-navigation/bottom-tabs';
import React from 'react';
import { Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useTheme } from '../../theme/ThemeProvider';
import { GlassBar } from '../ui/GlassBar';

const ICONS: Record<string, React.ComponentProps<typeof Ionicons>['name']> = {
  index: 'home-outline',
  chat: 'chatbubble-ellipses-outline',
  moments: 'heart-outline',
  settings: 'settings-outline',
};

/** 悬浮玻璃底栏。浅色页面不再垫一条深色条。 */
export function GlassTabBar({ state, descriptors, navigation }: BottomTabBarProps) {
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  return (
    <View pointerEvents="box-none" style={{ backgroundColor: 'transparent', paddingHorizontal: 16, paddingBottom: Math.max(insets.bottom, 12) }}>
      <GlassBar style={{ borderRadius: 28, flexDirection: 'row', padding: 6 }}>
        {state.routes.map((route, index) => {
          const focused = state.index === index;
          const title = descriptors[route.key].options.title || route.name;
          const onPress = () => {
            const event = navigation.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
            if (!focused && !event.defaultPrevented) navigation.navigate(route.name);
          };
          return (
            <Pressable
              key={route.key}
              accessibilityRole="button"
              accessibilityState={{ selected: focused }}
              accessibilityLabel={String(title)}
              onPress={onPress}
              style={{
                flex: 1, minHeight: 44, alignItems: 'center', justifyContent: 'center', gap: 2,
                paddingVertical: 6, borderRadius: 22,
                backgroundColor: focused ? colors.segmentOn : 'transparent',
              }}
            >
              <Ionicons name={ICONS[route.name] || 'ellipse-outline'} size={21} color={focused ? colors.text : colors.sub} />
              <Text style={{ fontSize: 11, fontWeight: focused ? '500' : '400', color: focused ? colors.text : colors.sub }}>
                {title}
              </Text>
            </Pressable>
          );
        })}
      </GlassBar>
    </View>
  );
}
