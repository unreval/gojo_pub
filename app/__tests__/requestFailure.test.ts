import { describeRequestFailure } from '../services/requestFailure';

test('a missing response is a network failure, and an HTTP status stays an HTTP error', () => {
  expect(describeRequestFailure(new Error('Network Error'), 'https://core.dreamlightgj.com')).toBe(
    '网络连不上（https://core.dreamlightgj.com）',
  );
  expect(describeRequestFailure({ message: 'timeout' })).toBe('网络连不上');
  expect(describeRequestFailure({ response: { status: 500 } }, 'https://core.dreamlightgj.com')).toBe(
    '服务器返回错误（500）',
  );
  expect(describeRequestFailure({ response: { status: 401 } })).toBe('服务器返回错误（401）');
});
