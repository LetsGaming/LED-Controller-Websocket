import type { ApiError } from './api/client'

export const strings = {
  strip: 'strip',
  allStrips: 'All strips',
  color: 'Color',
  effects: 'Effects',
  brightness: 'Brightness',
  on: 'On',
  off: 'Off',
  retry: 'Retry',
  reading: 'Reading',
  notResponding: 'Not responding',
  serverDown: 'Cannot reach the server',
}

const requestFailed = 'The request failed. Try again.'
const rejected = 'This change was not accepted. Reload the app, then try again.'
const outdated = 'The app and the server do not match. Update both, then reload.'

const errorMessages = new Map<string, string>([
  ['invalid_body', rejected],
  ['invalid_args', 'This value is not allowed. Choose another one.'],
  ['unknown_strip', 'This strip is not connected. Check its power and network, then try again.'],
  ['not_found', outdated],
  ['method_not_allowed', outdated],
  ['internal', 'The server had a problem. Try again.'],
  ['strip_error', 'The strip could not do this. Try again.'],
  ['strip_timeout', 'The strip did not answer. Check its power and network, then try again.'],
])

export function messageFor(error: ApiError): string {
  if (error.kind === 'unreachable') return `${strings.serverDown}. Check that it is running, then try again.`
  return errorMessages.get(error.code ?? '') ?? requestFailed
}
