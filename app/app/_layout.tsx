import { Stack, usePathname, useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import React, { useEffect, useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { loadAppConfig, SERVER_URL } from '../constants/theme';
import { initializeCharacterStorage } from '../services/characterStorage';
import { purgeUnscopedPrivateCache } from '../services/legacyCache';
import { authRedirect } from '../services/routeGuard';
import { currentToken, restoreSession, sessionEpoch, subscribeSession, syncDevicePush } from '../services/session';
import { ThemeProvider, useTheme } from '../theme';

export default function RootLayout() {
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <ThemeProvider>
          <RootNavigator />
        </ThemeProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}

function RootNavigator() {
  const router = useRouter();
  const pathname = usePathname();
  const { colors, resolvedMode } = useTheme();
  const [ready, setReady] = useState(false);
  const [authed, setAuthed] = useState(false);
  const [epoch, setEpoch] = useState(0);

  useEffect(() => {
    const stop = subscribeSession(() => {
      setAuthed(!!currentToken());
      setEpoch(sessionEpoch());
    });
    (async () => {
      await loadAppConfig();
      const session = await restoreSession();
      if (session) {
        await purgeUnscopedPrivateCache();
        await syncDevicePush();
      }
      await initializeCharacterStorage(SERVER_URL, session?.id || '');
      setAuthed(!!session);
      setEpoch(sessionEpoch());
      setReady(true);
    })();
    return stop;
  }, []);

  useEffect(() => {
    if (!ready) return;
    const next = authRedirect(authed, pathname);
    if (next) router.replace(next);
  }, [ready, authed, pathname, router]);

  if (!ready) {
    return (
      <View style={{ flex: 1, backgroundColor: colors.bg, alignItems: 'center', justifyContent: 'center' }}>
        <ActivityIndicator color={colors.accent} />
      </View>
    );
  }

  return (
    <>
      <Stack key={String(epoch)} screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg } }}>
        <Stack.Screen name="login" />
        <Stack.Screen name="register" />
        <Stack.Screen name="terms" />
        <Stack.Screen name="privacy" />
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="chat" />
        <Stack.Screen name="diary" />
        <Stack.Screen name="character" />
        <Stack.Screen name="calendar" />
        <Stack.Screen name="accounting" />
        <Stack.Screen name="memory" />
        <Stack.Screen name="appearance" />
        <Stack.Screen name="switch-main" />
        <Stack.Screen name="admin-settings" />
        <Stack.Screen name="sticky" />
        <Stack.Screen name="membership" />
        <Stack.Screen name="model-source" />
        <Stack.Screen name="sticker" />
        <Stack.Screen name="chat-background" />
        <Stack.Screen name="chat-search" />
        <Stack.Screen name="voice-call" />
        <Stack.Screen name="video-call" />
      </Stack>
      <StatusBar style={resolvedMode === 'dark' ? 'light' : 'dark'} />
    </>
  );
}
