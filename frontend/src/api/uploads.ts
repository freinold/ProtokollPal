export interface MediaFormat {
  id: string
  extension: string
  contentType: string
  kind: 'AUDIO' | 'VIDEO'
}

export type UploadMode = 'SINGLE' | 'MULTIPART'

/**
 * Known upload statuses. The union with `string & {}` keeps autocomplete for the
 * known values while tolerating statuses a newer backend may introduce.
 */
export type UploadStatus =
  'INTENT_CREATED' | 'UPLOADING' | 'VALIDATING' | 'COMPLETED' | 'ABORTED' | 'FAILED' | (string & {})

export interface UploadPart {
  partNumber: number
  size: number
  eTag: string
}

export interface UploadIntent {
  id: string
  originalFilename: string
  mediaFormat: string
  contentType: string
  declaredSizeBytes: number
  mode: UploadMode
  partSizeBytes: number | null
  totalParts: number
  status: UploadStatus
  expiresAt: string
  uploadUrl: string | null
  parts: UploadPart[]
  actualSizeBytes?: number | null
  objectVersionId?: string | null
}

export interface CreateUploadIntentRequest {
  filename: string
  sizeBytes: number
  format: string
}

export interface PartUploadUrl {
  uploadUrl: string
  expiresAt: string
}

export type UploadStage =
  'validating' | 'requesting' | 'uploading' | 'completing' | 'done' | 'failed'

export interface UploadProgress {
  stage: UploadStage
  fraction: number
  bytesUploaded: number
  totalBytes: number
  uploadId?: string
  partNumber?: number
  totalParts?: number
}

export interface UploadApi {
  createIntent(request: CreateUploadIntentRequest): Promise<UploadIntent>
  getUpload(id: string): Promise<UploadIntent>
  createPartUpload(id: string, partNumber: number): Promise<PartUploadUrl>
  putWithProgress(url: string, body: Blob, onProgress: (fraction: number) => void): Promise<void>
  completeUpload(id: string): Promise<UploadIntent>
  abortUpload(id: string): Promise<UploadIntent>
}

export class UploadApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'UploadApiError'
    this.status = status
  }
}

/** Same-origin entry point; the gateway routes /api/backend/** to the backend service. */
export const UPLOADS_API_BASE_URL = '/api/backend/v1/uploads'

export function listMediaFormats(baseUrl: string = UPLOADS_API_BASE_URL): Promise<MediaFormat[]> {
  return requestJson<MediaFormat[]>(`${baseUrl}/formats`)
}

export function createUploadApi(baseUrl: string = UPLOADS_API_BASE_URL): UploadApi {
  const uploadUrl = (id: string) => `${baseUrl}/${encodeURIComponent(id)}`

  return {
    createIntent: (request) =>
      requestJson<UploadIntent>(baseUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request),
      }),
    getUpload: (id) => requestJson<UploadIntent>(uploadUrl(id)),
    createPartUpload: (id, partNumber) =>
      requestJson<PartUploadUrl>(`${uploadUrl(id)}/parts/${partNumber}`, { method: 'POST' }),
    putWithProgress: (url, body, onProgress) => putBlobWithProgress(url, body, onProgress),
    completeUpload: (id) =>
      requestJson<UploadIntent>(`${uploadUrl(id)}/complete`, { method: 'POST' }),
    abortUpload: (id) => requestJson<UploadIntent>(`${uploadUrl(id)}/abort`, { method: 'POST' }),
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, withRefarchCsrfToken(init))
  if (!response.ok) {
    throw new UploadApiError(response.status, await responseErrorMessage(response))
  }
  return (await response.json()) as T
}

function withRefarchCsrfToken(init?: RequestInit): RequestInit | undefined {
  const method = (init?.method ?? 'GET').toUpperCase()
  if (['GET', 'HEAD', 'TRACE', 'OPTIONS'].includes(method) || typeof document === 'undefined') {
    return init
  }
  const cookie = document.cookie
    .split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith('XSRF-TOKEN='))
  if (!cookie) {
    return init
  }

  const encodedToken = cookie.slice('XSRF-TOKEN='.length)
  let token = encodedToken
  try {
    token = decodeURIComponent(encodedToken)
  } catch {
    // Send the raw cookie value if it contains a malformed escape sequence.
  }
  const headers = new Headers(init?.headers)
  headers.set('X-XSRF-TOKEN', token)
  return { ...init, headers }
}

async function responseErrorMessage(response: Response): Promise<string> {
  try {
    const problem = (await response.json()) as { detail?: unknown; message?: unknown }
    if (typeof problem.detail === 'string' && problem.detail.length > 0) {
      return problem.detail
    }
    if (typeof problem.message === 'string' && problem.message.length > 0) {
      return problem.message
    }
  } catch {
    // Non-JSON error body; fall back to the status line below.
  }
  return `Request failed with status ${response.status}`
}

/**
 * PUTs a blob to a presigned RustFS URL. XMLHttpRequest is used because fetch does
 * not expose upload progress. No Content-Type header is set explicitly so the
 * presigned URL signature stays valid.
 */
function putBlobWithProgress(
  url: string,
  body: Blob,
  onProgress: (fraction: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', url)
    xhr.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress(event.loaded / event.total)
      }
    })
    xhr.addEventListener('load', () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve()
      } else {
        reject(new UploadApiError(xhr.status, `Storage upload failed with status ${xhr.status}`))
      }
    })
    xhr.addEventListener('error', () => {
      reject(new Error('Storage upload failed because of a network error'))
    })
    xhr.addEventListener('abort', () => {
      reject(new Error('Storage upload was aborted'))
    })
    xhr.send(body)
  })
}
