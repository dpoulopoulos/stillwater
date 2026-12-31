import { client } from '@/api/client.gen'

/** The error of a request to the backend that failed. */
export class ApiError extends Error {
  /** The status code of the answer. It is undefined when no answer came, for example with no network. */
  readonly status: number | undefined
  /** The body of the answer: the parsed JSON, or the text when the body is not JSON. */
  readonly body: unknown

  constructor(
    message: string,
    options: { status: number | undefined; body?: unknown; cause?: unknown },
  ) {
    super(message, { cause: options.cause })
    this.name = 'ApiError'
    this.status = options.status
    this.body = options.body
  }
}

/** Make the text that a screen shows to the person for a request that failed. */
export function failureText(error: ApiError): string {
  // No answer came, or the backend failed. The message of such an error is not for a person.
  if (error.status === undefined || error.status >= 500) {
    return 'The server does not answer. Load the page again in a moment.'
  }
  // The backend refused the request, and its message tells the reason.
  return error.message
}

/**
 * Make the text that a form shows to the person for a change that failed. The API client
 * gives no type to the error of a change, so this function accepts each value.
 */
export function saveFailureText(error: unknown): string {
  // The backend refused the change, and its message tells the reason.
  if (error instanceof ApiError && error.status !== undefined && error.status < 500) {
    return error.message
  }
  // No answer came, or the backend failed. The message of such an error is not for a person.
  return 'The server does not answer. Try again in a moment.'
}

// TanStack Query gives this type to the error of each query. The query options of the API
// client throw on a failure, so the rule below makes the type true.
declare module '@tanstack/react-query' {
  interface Register {
    defaultError: ApiError
  }
}

/** Give the text of one entry of a validation refusal, as a sentence. */
function entryMessage(entry: unknown): string | undefined {
  if (typeof entry !== 'object' || entry === null || !('msg' in entry)) return undefined
  if (typeof entry.msg !== 'string' || entry.msg === '') return undefined
  // Not each message of Pydantic ends with a period.
  return /[.!?]$/.test(entry.msg) ? entry.msg : `${entry.msg}.`
}

/** Make the message of a refusal. FastAPI puts the reason in `detail`, but not always as text. */
function refusalMessage(body: unknown, status: number | undefined): string {
  if (typeof body === 'object' && body !== null && 'detail' in body) {
    if (typeof body.detail === 'string') return body.detail
    // A validation refusal has one entry for each value that breaks a rule.
    if (Array.isArray(body.detail)) {
      const messages = body.detail.map(entryMessage).filter((message) => message !== undefined)
      if (messages.length > 0) return messages.join(' ')
    }
  }
  return `The request failed with status ${status}.`
}

// The client throws what it has: the body of a refusal, or the error of `fetch`. Neither
// has the status code, and the body is not an `Error`. Put each one in an `ApiError`.
client.interceptors.error.use((error, response, _request, options) => {
  // A call that does not throw gives the body of the answer in its `error` field, and the
  // type of that field comes from the schema. Keep the body there.
  const throws = options.throwOnError ?? client.getConfig().throwOnError
  if (!throws) return error

  const status = response?.status
  // No answer came, or the client could not read the answer.
  if (error instanceof Error) return new ApiError(error.message, { status, cause: error })
  return new ApiError(refusalMessage(error, status), { status, body: error })
})
