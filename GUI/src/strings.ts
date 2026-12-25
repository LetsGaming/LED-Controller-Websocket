import type { ApiError } from './api/client'

const APP_NAME = 'LED Controller'

export const strings = {
  strip: 'strip',
  appTitle: 'Strips',
  pageTitle: (page: string) => `${page}, ${APP_NAME}`,
  unknownStrip: 'Strip',
  back: 'Back',
  notSet: 'Not set',
  allOn: 'All on',
  allOff: 'All off',
  noStrips: 'No strips connected',
  connectStrip:
    "Enter this server's address in the configuration of the strip client, then start the client. The strip appears here when it connects.",
  checkServer: 'Check that the server is running, then try again.',
  checkStrip: 'Check the power and network of the strip, then try again.',
  effectsFailed: 'The effect list did not load. Check the server, then try again.',
  startColor: 'Start color',
  endColor: 'End color',
  stripFailed: (stripName: string, problem: string) => `${stripName}: ${problem}`,
  allStrips: 'All strips',
  color: 'Color',
  effects: 'Effects',
  brightness: 'Brightness',
  filter: 'Filter',
  allEffects: 'All',
  selectedEffect: (group: string, name: string) => `${group}: ${name}`,
  on: 'On',
  off: 'Off',
  onWithEffect: (effectLabel: string) => `On, ${effectLabel}`,
  retry: 'Retry',
  reading: 'Reading',
  notResponding: 'Not responding',
  serverDown: 'Cannot reach the server',
  power: (stripName: string) => `Power ${stripName}`,
  updatedAgo: (minutes: number) => (minutes < 1 ? 'Updated less than 1 min ago' : `Updated ${minutes} min ago`),
  openStrip: 'Open strip',
  mode: 'Mode',
  schedule: 'Schedule',
  turnOn: 'Turn on',
  turnOff: 'Turn off',
  turnOnTime: 'Turn-on time',
  turnOffTime: 'Turn-off time',
  never: 'Never',
  atTime: 'Time',
  atSunset: 'Sunset',
  sunsetOffset: 'Offset',
  exactlySunset: 'At sunset',
  beforeSunset: (minutes: number) => `${minutes} min before sunset`,
  afterSunset: (minutes: number) => `${minutes} min after sunset`,
  customColor: 'Custom color',
  hue: 'Hue',
  saturation: 'Saturation',
  colorNumber: (position: number) => `Color ${position}`,
  removeColor: (position: number) => `Remove color ${position}`,
  addColor: 'Add color',
  colorNames: {
    warmWhite: 'Warm white',
    white: 'White',
    red: 'Red',
    orange: 'Orange',
    yellow: 'Yellow',
    green: 'Green',
    blue: 'Blue',
    purple: 'Purple',
  },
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
  if (error.kind === 'unreachable') return `${strings.serverDown}. ${strings.checkServer}`
  return errorMessages.get(error.code ?? '') ?? requestFailed
}
