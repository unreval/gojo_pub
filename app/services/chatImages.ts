import * as FileSystem from 'expo-file-system/legacy';
import * as ImagePicker from 'expo-image-picker';
import { imageDirectory, type Scope } from './characterStorage';

export type PickedPhoto = { uri: string; base64: string; mediaType: string };

async function ensureDir(scope: Scope) {
  const dir = imageDirectory(scope);
  const info = await FileSystem.getInfoAsync(dir);
  if (!info.exists) await FileSystem.makeDirectoryAsync(dir, { intermediates: true });
  return dir;
}

/** 系统照片选择器。不申请整个图库的权限，选中后复制到 App 私有目录。 */
export async function pickLibraryPhoto(scope: Scope): Promise<PickedPhoto | null> {
  const result = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ['images'],
    quality: 0.7,
    base64: true,
  });
  if (result.canceled || !result.assets?.[0]?.base64) return null;
  const asset = result.assets[0];
  const dir = await ensureDir(scope);
  const uri = `${dir}${Date.now()}.img`;
  await FileSystem.copyAsync({ from: asset.uri, to: uri });
  return { uri, base64: asset.base64!, mediaType: asset.mimeType || 'image/jpeg' };
}

/** 拍摄仍要相机权限。成片同样复制到私有目录。 */
export async function pickCameraPhoto(scope: Scope): Promise<PickedPhoto | 'denied' | null> {
  const { status } = await ImagePicker.requestCameraPermissionsAsync();
  if (status !== 'granted') return 'denied';
  const result = await ImagePicker.launchCameraAsync({
    mediaTypes: ['images'],
    quality: 0.7,
    base64: true,
  });
  if (result.canceled || !result.assets?.[0]?.base64) return null;
  const asset = result.assets[0];
  const dir = await ensureDir(scope);
  const uri = `${dir}${Date.now()}.img`;
  await FileSystem.copyAsync({ from: asset.uri, to: uri });
  return { uri, base64: asset.base64!, mediaType: asset.mimeType || 'image/jpeg' };
}
