type FailedRequest = {
  response?: { status?: number };
};

/** 没有响应是网络问题；服务器回了状态码就带上码，不再一律说连不上。 */
export function describeRequestFailure(error: unknown, server = ''): string {
  const status = (error as FailedRequest | null)?.response?.status;
  if (typeof status === 'number') return `服务器返回错误（${status}）`;
  return server ? `网络连不上（${server}）` : '网络连不上';
}
