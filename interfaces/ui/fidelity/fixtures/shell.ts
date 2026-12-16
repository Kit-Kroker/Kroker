import type { Scenario } from './index'

// T1403 shell-frame/toast states. The failed-composer scenario makes the
// home composer fail its POST so a failed toast renders; the /me scenarios
// drive the D7 screens (401 → sign-in, 500 → error).

/** The failed toast appears after submitting the home composer. */
export const toastFail: Scenario = {
  'POST /chat/threads': {
    status: 500,
    body: {
      type: 'about:blank',
      title: 'Internal Server Error',
      status: 500,
      detail: 'The chat thread could not be created.',
      code: 'internal_error',
    },
  },
}

/** T1403/D7: identity fails → the sign-in screen. */
export const meUnauth: Scenario = {
  'GET /me': {
    status: 401,
    body: {
      type: 'about:blank',
      title: 'Unauthenticated',
      status: 401,
      detail: 'No valid session cookie or token.',
      code: 'unauthenticated',
    },
  },
}

/** T1403/D7: identity read fails → the error screen. */
export const meError: Scenario = {
  'GET /me': {
    status: 500,
    body: {
      type: 'about:blank',
      title: 'Internal Server Error',
      status: 500,
      detail: 'The console could not load your identity.',
      code: 'internal_error',
    },
  },
}
