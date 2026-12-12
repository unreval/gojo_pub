import { useRouter } from 'expo-router';
import React from 'react';
import { Pressable, ScrollView, Switch, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppBackground } from '../components/ui/AppBackground';
import { GlassCard } from '../components/ui/GlassCard';
import {
  ACCENT_IDS,
  ACCENTS,
  FONT_SCALE_LABEL,
  FONT_SCALES,
  MODE_LABEL,
  MODES,
} from '../theme/tokens';
import { useTheme } from '../theme/ThemeProvider';

export default function AppearanceScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const {
    colors, fonts, mode, resolvedMode, accent, fontScale, reduceTransparency,
    setMode, setAccent, setFontScale, setReduceTransparency,
  } = useTheme();

  return (
    <AppBackground>
      <ScrollView
        contentContainerStyle={{
          paddingTop: insets.top + 12,
          paddingHorizontal: 16,
          paddingBottom: insets.bottom + 32,
          gap: 16,
        }}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44 }}>
          <Pressable accessibilityRole="button" accessibilityLabel="返回" onPress={() => router.back()} hitSlop={8} style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}>
            <Text style={{ color: colors.text, fontSize: 28, lineHeight: 32 }}>‹</Text>
          </Pressable>
          <Text accessibilityRole="header" style={{ flex: 1, textAlign: 'center', fontFamily: fonts.title, fontSize: 20, color: colors.text, marginRight: 44 }}>外观</Text>
        </View>

        <View style={{ gap: 6 }}>
          <Text style={{ marginHorizontal: 6, fontFamily: fonts.japanese, fontSize: 13, color: colors.sub }}>显示</Text>
          <GlassCard style={{ borderRadius: 20, padding: 8, flexDirection: 'row', gap: 6 }}>
            {MODES.map((item) => {
              const on = mode === item;
              return (
                <Pressable
                  key={item}
                  accessibilityRole="button"
                  accessibilityState={{ selected: on }}
                  onPress={() => setMode(item)}
                  style={{
                    flex: 1,
                    minHeight: 44,
                    borderRadius: 16,
                    alignItems: 'center',
                    justifyContent: 'center',
                    backgroundColor: on ? colors.segmentOn : 'transparent',
                  }}
                >
                  <Text style={{ color: colors.text, fontSize: 14, fontWeight: on ? '600' : '400' }}>{MODE_LABEL[item]}</Text>
                </Pressable>
              );
            })}
          </GlassCard>
          <Text style={{ marginHorizontal: 6, fontSize: 12, lineHeight: 18, color: colors.sub }}>
            跟随系统时，只看手机现在是浅色还是深夜。
          </Text>
        </View>

        <View style={{ gap: 6 }}>
          <Text style={{ marginHorizontal: 6, fontFamily: fonts.japanese, fontSize: 13, color: colors.sub }}>主题色 · 都调低了饱和度，久看不刺眼</Text>
          <GlassCard style={{ borderRadius: 20, paddingVertical: 14, paddingHorizontal: 8, flexDirection: 'row' }}>
            {ACCENT_IDS.map((id) => {
              const on = accent === id;
              const swatch = resolvedMode === 'dark' ? ACCENTS[id].dark : ACCENTS[id].light;
              return (
                <Pressable
                  key={id}
                  accessibilityRole="button"
                  accessibilityLabel={ACCENTS[id].name}
                  accessibilityState={{ selected: on }}
                  onPress={() => setAccent(id)}
                  style={{ flex: 1, minHeight: 64, alignItems: 'center', justifyContent: 'center', gap: 6 }}
                >
                  <View style={{
                    width: 28,
                    height: 28,
                    borderRadius: 14,
                    backgroundColor: swatch,
                    borderWidth: on ? 2 : 0,
                    borderColor: colors.text,
                  }} />
                  <Text style={{ fontSize: 11, color: on ? colors.text : colors.sub }}>{ACCENTS[id].name}</Text>
                </Pressable>
              );
            })}
          </GlassCard>
        </View>

        <View style={{ gap: 6 }}>
          <Text style={{ marginHorizontal: 6, fontFamily: fonts.japanese, fontSize: 13, color: colors.sub }}>聊天字号</Text>
          <GlassCard style={{ borderRadius: 20, padding: 8, flexDirection: 'row', gap: 6 }}>
            {FONT_SCALES.map((item) => {
              const on = fontScale === item;
              return (
                <Pressable
                  key={item}
                  accessibilityRole="button"
                  accessibilityState={{ selected: on }}
                  onPress={() => setFontScale(item)}
                  style={{
                    flex: 1,
                    minHeight: 44,
                    borderRadius: 16,
                    alignItems: 'center',
                    justifyContent: 'center',
                    backgroundColor: on ? colors.segmentOn : 'transparent',
                  }}
                >
                  <Text style={{ color: colors.text, fontSize: 14, fontWeight: on ? '600' : '400' }}>{FONT_SCALE_LABEL[item]}</Text>
                </Pressable>
              );
            })}
          </GlassCard>
        </View>

        <GlassCard style={{ borderRadius: 20, paddingHorizontal: 16, paddingVertical: 12, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={{ fontSize: 15, color: colors.text }}>减少透明效果</Text>
            <Text style={{ fontSize: 12, lineHeight: 18, color: colors.sub }}>底栏、卡片和输入框改用实色。</Text>
          </View>
          <Switch
            accessibilityLabel="减少透明效果"
            value={reduceTransparency}
            onValueChange={setReduceTransparency}
            trackColor={{ false: colors.trackOff, true: colors.accent }}
            thumbColor={colors.opaque}
          />
        </GlassCard>
      </ScrollView>
    </AppBackground>
  );
}
