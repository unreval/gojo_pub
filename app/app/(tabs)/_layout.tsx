// ★ tab bar 底部适配三键/手势条：用 useSafeAreaInsets 拿真实高度
import { Tabs } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { C } from '../../constants/theme';

export default function TabLayout() {
  const insets = useSafeAreaInsets();
  const bottomInset = insets.bottom;   // 三键机 ~48, 手势机 ~20, 无按键 0

  return (
    <Tabs screenOptions={{
      headerShown: false,
      tabBarStyle: {
        backgroundColor: C.card,
        borderTopColor: C.border,
        borderTopWidth: 1,
        paddingBottom: bottomInset + 8,
        paddingTop: 8,
        height: 60 + bottomInset,
      },
      tabBarActiveTintColor: C.accent2,
      tabBarInactiveTintColor: C.textMute,
      tabBarLabelStyle: { fontSize: 10 },
    }}>
      <Tabs.Screen name="index"    options={{ title:'首页', tabBarIcon:()=>null, tabBarLabel:'🏠 首页' }}/>
      <Tabs.Screen name="chat"     options={{ title:'消息', tabBarIcon:()=>null, tabBarLabel:'💬 消息' }}/>
      <Tabs.Screen name="moments"  options={{ title:'朋友圈', tabBarIcon:()=>null, tabBarLabel:'🌸 朋友圈' }}/>
      <Tabs.Screen name="settings" options={{ title:'设置', tabBarIcon:()=>null, tabBarLabel:'⚙️ 设置' }}/>
    </Tabs>
  );
}