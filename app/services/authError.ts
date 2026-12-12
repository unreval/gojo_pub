type HeaderBag = Record<string, string> | { get?: (name: string) => string | null };

type AuthFailure = {
  message?: string;
  response?: {
    status?: number;
    data?: { error?: string };
    headers?: HeaderBag;
  };
};

function headerValue(headers: HeaderBag | undefined, name: string): string {
  if (!headers) return '';
  if (typeof (headers as { get?: unknown }).get === 'function') {
    const read = (headers as { get: (name: string) => string | null }).get;
    return String(read(name) || read(name.toLowerCase()) || '');
  }
  const bag = headers as Record<string, string>;
  return String(bag[name] || bag[name.toLowerCase()] || '');
}

/** 登录和注册共用的错误文案。连不上时带上这次要用的地址。 */
export function authErrorMessage(error: unknown, server: string): string {
  const err = (error || {}) as AuthFailure;
  const status = err.response?.status;
  const serverError = err.response?.data?.error || '';
  if (status === 409) return '用户名已被占用';
  if (status === 401) return '用户名或密码错误';
  if (status === 429) {
    const seconds = Number.parseInt(headerValue(err.response?.headers, 'retry-after'), 10);
    if (Number.isFinite(seconds) && seconds > 0) return `操作太频繁，请 ${seconds} 秒后再试`;
    return '操作太频繁，请稍后再试';
  }
  if (status === 400 && serverError.includes('邀请码')) return '邀请码无效或已用完';
  if (!err.response) return `连不上服务器\n${server}`;
  if (serverError) return serverError;
  return err.message || '请求失败';
}
