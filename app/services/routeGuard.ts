const PUBLIC_ROUTES = new Set(['/login', '/register']);

/** 未登录只能停在登录和注册。已登录再进这两页就回首页。 */
export function authRedirect(authed: boolean, pathname: string): '/login' | '/(tabs)' | null {
  const path = pathname.split('?')[0].replace(/\/+$/, '') || '/';
  const onPublic = PUBLIC_ROUTES.has(path);
  if (!authed && !onPublic) return '/login';
  if (authed && onPublic) return '/(tabs)';
  return null;
}
