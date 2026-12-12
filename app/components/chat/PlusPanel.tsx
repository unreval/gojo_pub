import React from 'react';
import { Alert, Pressable, Text, View } from 'react-native';
import { GlassBar } from '../ui/GlassBar';
import { useTheme } from '../../theme/ThemeProvider';

type Props = {
  vision: boolean;
  onPhoto: () => void;
  onCamera: () => void;
  onDay: () => void;
  onMemory: () => void;
};

const LABELS = ['照片', '拍摄', '他的一天', '他记得的', '视频通话', '语音通话'] as const;

export function PlusPanel({ vision, onPhoto, onCamera, onDay, onMemory }: Props) {
  const { colors, type } = useTheme();
  const blocked = () => Alert.alert('当前模型不支持看图');
  const soon = (name: string) => Alert.alert(name, '即将上线');
  const items: { label: (typeof LABELS)[number]; dim: boolean; onPress: () => void }[] = [
    { label: '照片', dim: !vision, onPress: vision ? onPhoto : blocked },
    { label: '拍摄', dim: !vision, onPress: vision ? onCamera : blocked },
    { label: '他的一天', dim: false, onPress: onDay },
    { label: '他记得的', dim: false, onPress: onMemory },
    { label: '视频通话', dim: false, onPress: () => soon('视频通话') },
    { label: '语音通话', dim: false, onPress: () => soon('语音通话') },
  ];
  return (
    <GlassBar style={{ marginHorizontal: 12, marginBottom: 12, borderRadius: 20, paddingVertical: 18, paddingHorizontal: 8 }}>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
        {items.map((item) => (
          <Pressable key={item.label} onPress={item.onPress} accessibilityRole="button" style={{ width: '25%', alignItems: 'center', marginBottom: 14, opacity: item.dim ? 0.35 : 1 }}>
            <View style={{ width: 58, height: 58, borderRadius: 16, backgroundColor: colors.soft, alignItems: 'center', justifyContent: 'center', marginBottom: 6 }}>
              <Text style={{ color: colors.text, fontSize: 12 }}>{item.label.slice(0, 1)}</Text>
            </View>
            <Text style={{ color: colors.sub, fontSize: type.caption }}>{item.label}</Text>
          </Pressable>
        ))}
      </View>
    </GlassBar>
  );
}
