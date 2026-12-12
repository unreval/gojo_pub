import React from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { radius, space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';
import { GlassBar } from './GlassBar';

type Props = {
  visible: boolean;
  onClose: () => void;
  title?: string;
  children?: React.ReactNode;
};

/** 底部弹层。模糊走 GlassBar，减少透明效果时同样变成不透明底。 */
export function Sheet({ visible, onClose, title, children }: Props) {
  const { colors, fonts, type } = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <View style={styles.root}>
        <Pressable style={[styles.backdrop, { backgroundColor: colors.scrim }]} onPress={onClose} accessibilityLabel="关闭" />
        <GlassBar style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, space.lg) }]}>
          {title ? (
            <Text style={{ fontFamily: fonts.title, fontSize: type.title, color: colors.text, marginBottom: space.md }}>
              {title}
            </Text>
          ) : null}
          {children}
        </GlassBar>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { ...StyleSheet.absoluteFillObject },
  sheet: {
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    borderBottomWidth: 0,
    paddingHorizontal: space.lg,
    paddingTop: space.lg,
  },
});
