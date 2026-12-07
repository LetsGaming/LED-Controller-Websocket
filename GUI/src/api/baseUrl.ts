export function buildBaseUrl(baseUrl: string, port?: number): string {
  const origin = baseUrl.replace(/\/+$/, '')
  return port && port > 0 ? `${origin}:${port}` : origin
}
