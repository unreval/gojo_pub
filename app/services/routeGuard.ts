const OPEN_ROUTES = new Set(['/login', '/register', '/terms', '/privacy']);
const AUTH_SCREENS = new Set(['/login', '/register']);

/** 未登录只能停在登录、注册和协议占位页。已登录再进登录或注册就回首页。 */
export function authRedirect(authed: boolean, pathname: string): '/login' | '/(tabs)' | null {
  const path = pathname.split('?')[0].replace(/\/+$/, '') || '/';
  if (!authed && !OPEN_ROUTES.has(path)) return '/login';
  if (authed && AUTH_SCREENS.has(path)) return '/(tabs)';
  return null;
}
