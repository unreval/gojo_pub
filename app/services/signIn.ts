import { serverOriginOf } from '../constants/theme';
import { purgeUnscopedPrivateCache } from './legacyCache';
import { adoptSession, syncDevicePush } from './session';

export async function signInWithAuthResponse(url: string, data: {
  token: string;
  user: { id: string; username: string; is_admin?: boolean };
}) {
  await adoptSession({
    token: data.token,
    id: data.user.id,
    username: data.user.username,
    isAdmin: !!data.user.is_admin,
    serverOrigin: serverOriginOf(url),
  });
  await purgeUnscopedPrivateCache();
  await syncDevicePush();
}
