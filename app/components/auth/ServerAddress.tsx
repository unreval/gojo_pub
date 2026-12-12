import React, { useState } from 'react';
import { Text, TouchableOpacity, View } from 'react-native';
import { DEFAULT_SERVER_URL, checkServerUrl, setServerUrl } from '../../constants/theme';
import { space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';
import { TextField } from '../ui/TextField';

function normalized(raw: string): string | null {
  try { return checkServerUrl(raw); } catch { return null; }
}

/** 地址一直露在页面上。不是默认地址时可以一键改回去。改地址仍走 checkServerUrl。 */
export function ServerAddress({ value, onChangeText }: { value: string; onChangeText: (value: string) => void }) {
  const { colors, type } = useTheme();
  const [advanced, setAdvanced] = useState(false);
  const custom = normalized(value) !== normalized(DEFAULT_SERVER_URL);

  const restore = async () => {
    const url = await setServerUrl(DEFAULT_SERVER_URL);
    onChangeText(url);
  };

  return (
    <View style={{ gap: space.sm }}>
      <Text style={{ color: colors.sub, fontSize: type.caption }}>当前服务器</Text>
      <Text selectable style={{ color: colors.text, fontSize: type.caption }}>{value}</Text>
      {custom ? (
        <>
          <Text style={{ color: colors.sub, fontSize: 12, lineHeight: 18 }}>
            当前不是默认服务器。如果登录失败，先恢复默认再试。
          </Text>
          <TouchableOpacity accessibilityRole="button" onPress={restore}>
            <Text style={{ color: colors.accent, fontSize: type.body }}>恢复默认</Text>
          </TouchableOpacity>
        </>
      ) : null}
      <TouchableOpacity accessibilityRole="button" onPress={() => setAdvanced((open) => !open)}>
        <Text style={{ color: colors.sub, fontSize: type.caption }}>{advanced ? '收起高级' : '高级'}</Text>
      </TouchableOpacity>
      {advanced ? (
        <TextField
          value={value}
          onChangeText={onChangeText}
          placeholder="后端地址 https://..."
          autoCapitalize="none"
          autoCorrect={false}
          testID="server-url"
        />
      ) : null}
    </View>
  );
}
