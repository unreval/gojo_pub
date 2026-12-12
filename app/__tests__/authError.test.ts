import { authErrorMessage } from '../services/authError';

const server = 'https://old.example';

test('auth errors use the fixed copy', () => {
  expect(authErrorMessage({ response: { status: 409, data: { error: '用户名已存在' } } }, server)).toBe('用户名已被占用');
  expect(authErrorMessage({ response: { status: 401, data: { error: '登录失败' } } }, server)).toBe('用户名或密码错误');
  expect(authErrorMessage({ response: { status: 400, data: { error: '邀请码无效' } } }, server)).toBe('邀请码无效或已用完');
  expect(authErrorMessage({
    response: { status: 429, headers: { 'retry-after': '15' }, data: { error: '请求过于频繁' } },
  }, server)).toBe('操作太频繁，请 15 秒后再试');
  expect(authErrorMessage({
    response: { status: 429, headers: { get: (name: string) => (name.toLowerCase() === 'retry-after' ? '8' : null) } },
  }, server)).toBe('操作太频繁，请 8 秒后再试');
});

test('a network failure names the server that was contacted', () => {
  const message = authErrorMessage(new Error('Network Error'), server);
  expect(message).toContain('连不上服务器');
  expect(message).toContain(server);
});
