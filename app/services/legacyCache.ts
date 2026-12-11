import AsyncStorage from '@react-native-async-storage/async-storage';

const FLAG = 'legacy_private_purged';

const KEEP = new Set([
  'server_url',
  'gojo_server_url',
  FLAG,
]);

/** 已经按用户隔开的键。主题和服务器地址也不动。 */
function alreadyScoped(key: string): boolean {
  return key.startsWith('chat_v2:')
    || key.startsWith('character_delete:')
    || key.startsWith('chat_scope:')
    || key.startsWith('u:');
}

const PRIVATE_EXACT = new Set([
  'user_id',
  'gojo_user_id',
  'gojo_proactive_state',
  'gojo_chat_days',
  'gojo_accounting_insight_v1',
  'chat_legacy_owner_v1',
]);

const PRIVATE_PREFIX = [
  'chat_msgs_',
  'char_unread_',
  'task_note_',
  'task_ddl_',
  'group_read_count_',
];

function isUnscopedPrivate(key: string): boolean {
  if (KEEP.has(key) || alreadyScoped(key)) return false;
  if (PRIVATE_EXACT.has(key)) return true;
  return PRIVATE_PREFIX.some((prefix) => key.startsWith(prefix));
}

/** 升级后第一次登录：没有用户前缀的私人缓存直接删掉，不分配给任何账号。 */
export async function purgeUnscopedPrivateCache() {
  if (await AsyncStorage.getItem(FLAG) === '1') return;
  const keys = await AsyncStorage.getAllKeys();
  const drop = keys.filter(isUnscopedPrivate);
  if (drop.length) await AsyncStorage.multiRemove(drop);
  await AsyncStorage.setItem(FLAG, '1');
}
