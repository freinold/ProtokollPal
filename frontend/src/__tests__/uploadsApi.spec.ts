import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { UploadIntent } from '@/api/uploads'
import {
  createUploadApi,
  listMediaFormats,
  UPLOADS_API_BASE_URL,
  UploadApiError,
} from '@/api/uploads'

function intent(overrides: Partial<UploadIntent> = {}): UploadIntent {
  return {
    id: '7d4f36f4-92f2-4f48-9f3f-123456789abc',
    originalFilename: 'voice.wav',
    mediaFormat: 'wav',
    contentType: 'audio/wav',
    declaredSizeBytes: 12,
    mode: 'SINGLE',
    partSizeBytes: null,
    totalParts: 1,
    status: 'INTENT_CREATED',
    expiresAt: '2026-12-25T22:00:00Z',
    uploadUrl: 'https://storage.example.invalid/single',
    parts: [],
    ...overrides,
  }
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

type XhrEvent = { lengthComputable?: boolean; loaded?: number; total?: number }
type XhrListener = (event: XhrEvent) => void

class FakeXMLHttpRequest {
  static instances: FakeXMLHttpRequest[] = []

  method = ''
  url = ''
  status = 0
  body: unknown = null
  readonly requestHeaders = new Map<string, string>()
  private readonly listeners = new Map<string, XhrListener[]>()
  private readonly uploadListeners = new Map<string, XhrListener[]>()

  readonly upload = {
    addEventListener: (type: string, listener: XhrListener) => {
      this.addListener(this.uploadListeners, type, listener)
    },
  }

  constructor() {
    FakeXMLHttpRequest.instances.push(this)
  }

  open(method: string, url: string): void {
    this.method = method
    this.url = url
  }

  setRequestHeader(name: string, value: string): void {
    this.requestHeaders.set(name, value)
  }

  addEventListener(type: string, listener: XhrListener): void {
    this.addListener(this.listeners, type, listener)
  }

  send(body: unknown): void {
    this.body = body
  }

  emitUploadProgress(loaded: number, total: number): void {
    this.fire(this.uploadListeners, 'progress', { lengthComputable: true, loaded, total })
  }

  emitLoad(status: number): void {
    this.status = status
    this.fire(this.listeners, 'load', {})
  }

  emitError(): void {
    this.fire(this.listeners, 'error', {})
  }

  private addListener(
    target: Map<string, XhrListener[]>,
    type: string,
    listener: XhrListener,
  ): void {
    const listeners = target.get(type) ?? []
    listeners.push(listener)
    target.set(type, listeners)
  }

  private fire(target: Map<string, XhrListener[]>, type: string, event: XhrEvent): void {
    for (const listener of target.get(type) ?? []) {
      listener(event)
    }
  }
}

beforeEach(() => {
  document.cookie = 'XSRF-TOKEN=; Max-Age=0; Path=/'
  FakeXMLHttpRequest.instances = []
  vi.stubGlobal('fetch', vi.fn())
  vi.stubGlobal('XMLHttpRequest', FakeXMLHttpRequest)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('createUploadApi backend calls', () => {
  it('loads the authoritative media format registry from the backend', async () => {
    const formats = [{ id: 'wav', extension: 'wav', contentType: 'audio/wav', kind: 'AUDIO' }]
    vi.mocked(fetch).mockResolvedValue(jsonResponse(formats))

    await expect(listMediaFormats()).resolves.toEqual(formats)

    expect(fetch).toHaveBeenCalledWith(`${UPLOADS_API_BASE_URL}/formats`, undefined)
  })

  it('creates an intent with a JSON POST to the same-origin backend', async () => {
    const created = intent()
    vi.mocked(fetch).mockResolvedValue(jsonResponse(created, 201))
    const api = createUploadApi()

    const result = await api.createIntent({ filename: 'voice.wav', sizeBytes: 12, format: 'wav' })

    expect(fetch).toHaveBeenCalledTimes(1)
    const [url, init] = vi.mocked(fetch).mock.calls[0]
    expect(url).toBe(UPLOADS_API_BASE_URL)
    expect(init?.method).toBe('POST')
    expect(JSON.parse(String(init?.body))).toEqual({
      filename: 'voice.wav',
      sizeBytes: 12,
      format: 'wav',
    })
    expect(result).toEqual(created)
  })

  it('echoes the RefArch XSRF cookie in a header on unsafe requests', async () => {
    document.cookie = 'XSRF-TOKEN=test%20csrf%2Ftoken; Path=/'
    vi.mocked(fetch).mockResolvedValue(jsonResponse(intent({ status: 'COMPLETED' })))
    const api = createUploadApi()

    await api.completeUpload('abc')

    const [, init] = vi.mocked(fetch).mock.calls[0]
    expect(new Headers(init?.headers).get('X-XSRF-TOKEN')).toBe('test csrf/token')
  })

  it('fetches the server-side upload state for resume', async () => {
    const existing = intent({ status: 'UPLOADING' })
    vi.mocked(fetch).mockResolvedValue(jsonResponse(existing))
    const api = createUploadApi()

    const result = await api.getUpload(existing.id)

    expect(vi.mocked(fetch).mock.calls[0][0]).toBe(`${UPLOADS_API_BASE_URL}/${existing.id}`)
    expect(vi.mocked(fetch).mock.calls[0][1]?.method).toBeUndefined()
    expect(result).toEqual(existing)
  })

  it('requests presigned part URLs and completes or aborts uploads', async () => {
    vi.mocked(fetch).mockImplementation(async () =>
      jsonResponse({ uploadUrl: 'https://storage.example.invalid/part-2', expiresAt: 'later' }),
    )
    const api = createUploadApi()

    await api.createPartUpload('abc', 2)
    await api.completeUpload('abc')
    await api.abortUpload('abc')

    const calls = vi.mocked(fetch).mock.calls
    expect(calls[0][0]).toBe(`${UPLOADS_API_BASE_URL}/abc/parts/2`)
    expect(calls[0][1]?.method).toBe('POST')
    expect(calls[1][0]).toBe(`${UPLOADS_API_BASE_URL}/abc/complete`)
    expect(calls[1][1]?.method).toBe('POST')
    expect(calls[2][0]).toBe(`${UPLOADS_API_BASE_URL}/abc/abort`)
    expect(calls[2][1]?.method).toBe('POST')
  })

  it('surfaces the backend problem detail with the HTTP status', async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse({ detail: 'Declared size mismatch' }, 422))
    const api = createUploadApi()

    const failure = await api.completeUpload('abc').catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(UploadApiError)
    expect((failure as UploadApiError).status).toBe(422)
    expect((failure as Error).message).toBe('Declared size mismatch')
  })

  it('falls back to the status line for non-JSON error bodies', async () => {
    vi.mocked(fetch).mockResolvedValue(new Response('nope', { status: 500 }))
    const api = createUploadApi()

    await expect(api.getUpload('abc')).rejects.toThrow(/500/)
  })
})

describe('putWithProgress', () => {
  it('PUTs the blob to the presigned URL without extra headers and reports progress', async () => {
    const api = createUploadApi()
    const body = new Blob(['12345'])
    const fractions: number[] = []

    const pending = api.putWithProgress(
      'https://storage.example.invalid/single',
      body,
      (fraction) => fractions.push(fraction),
    )

    const xhr = FakeXMLHttpRequest.instances[0]
    expect(xhr.method).toBe('PUT')
    expect(xhr.url).toBe('https://storage.example.invalid/single')
    expect(xhr.body).toBe(body)
    expect(xhr.requestHeaders.size).toBe(0)

    xhr.emitUploadProgress(5, 10)
    xhr.emitLoad(200)
    await pending

    expect(fractions).toEqual([0.5])
  })

  it('rejects with the status when storage answers with an error', async () => {
    const api = createUploadApi()
    const pending = api.putWithProgress(
      'https://storage.example.invalid/single',
      new Blob(['x']),
      () => {},
    )

    FakeXMLHttpRequest.instances[0].emitLoad(403)

    await expect(pending).rejects.toThrow(/403/)
  })

  it('rejects on network errors', async () => {
    const api = createUploadApi()
    const pending = api.putWithProgress(
      'https://storage.example.invalid/single',
      new Blob(['x']),
      () => {},
    )

    FakeXMLHttpRequest.instances[0].emitError()

    await expect(pending).rejects.toThrow(/network/i)
  })
})
