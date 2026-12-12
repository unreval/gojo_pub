import { Stack, usePathname, useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import React, { useEffect, useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { C, loadAppConfig, SERVER_URL } from '../constants/theme';
import { initializeCharacterStorage } from '../services/characterStorage';
import { purgeUnscopedPrivateCache } from '../services/legacyCache';
import { currentToken, restoreSession, sessionEpoch, subscribeSession, syncDevicePush } from '../services/session';
import { ThemeProvider } from '../theme';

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
    const onAuth = pathname === '/login' || pathname === '/register';
    if (!authed && !onAuth) router.replace('/login');
    if (authed && onAuth) router.replace('/(tabs)');
  }, [ready, authed, pathname, router]);

  if (!ready) {
    return (
      <View style={{ flex: 1, backgroundColor: C.bg, alignItems: 'center', justifyContent: 'center' }}>
        <ActivityIndicator color={C.accent} />
      </View>
    );
  }

  return (
    <>
      <Stack key={String(epoch)} screenOptions={{ headerShown: false }}>
        <Stack.Screen name="login" />
        <Stack.Screen name="register" />
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="chat" />
        <Stack.Screen name="diary" />
        <Stack.Screen name="character" />
      </Stack>
      <StatusBar style="light" />
    </>
  );
}
