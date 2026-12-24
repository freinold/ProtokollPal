import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { MediaFormat, UploadApi, UploadIntent, UploadProgress } from '@/api/uploads'
import { UploadApiError } from '@/api/uploads'
import { uploadMediaFile, UPLOAD_SESSION_STORAGE_KEY } from '@/uploads/uploadMedia'

const wavFormat: MediaFormat = {
  id: 'wav',
  extension: 'wav',
  contentType: 'audio/wav',
  kind: 'AUDIO',
}

const formats = [wavFormat]

function mediaFile(name: string, contents = 'abcdefghijkl'): File {
  return new File([contents], name, { type: 'application/octet-stream' })
}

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
    status: 'UPLOADING',
    expiresAt: '2026-12-25T22:00:00Z',
    uploadUrl: 'https://storage.example.invalid/single',
    parts: [],
    ...overrides,
  }
}

function apiFor(currentIntent: UploadIntent): UploadApi {
  return {
    createIntent: vi.fn(async () => currentIntent),
    getUpload: vi.fn(async () => currentIntent),
    createPartUpload: vi.fn(async (_id: string, partNumber: number) => ({
      uploadUrl: `https://storage.example.invalid/part-${partNumber}`,
      expiresAt: '2026-12-24T22:15:00Z',
    })),
    putWithProgress: vi.fn(async () => undefined),
    completeUpload: vi.fn(async () => ({ ...currentIntent, status: 'COMPLETED' })),
    abortUpload: vi.fn(async () => ({ ...currentIntent, status: 'ABORTED' })),
  }
}

function seedSession(session: {
  uploadId: string
  filename: string
  sizeBytes: number
  formatId: string
}): void {
  window.localStorage.setItem(UPLOAD_SESSION_STORAGE_KEY, JSON.stringify(session))
}

beforeEach(() => {
  window.localStorage.clear()
})

describe('uploadMediaFile session handling', () => {
  it('starts a new intent when the stored session belongs to a different file', async () => {
    seedSession({ uploadId: 'other-id', filename: 'other.wav', sizeBytes: 999, formatId: 'wav' })
    const api = apiFor(intent())

    await uploadMediaFile({ file: mediaFile('voice.wav'), formats, api })

    expect(api.getUpload).not.toHaveBeenCalled()
    expect(api.createIntent).toHaveBeenCalledWith({
      filename: 'voice.wav',
      sizeBytes: 12,
      format: 'wav',
    })
  })

  it('returns an already-completed upload without uploading again', async () => {
    const file = mediaFile('voice.wav')
    seedSession({ uploadId: 'done-id', filename: file.name, sizeBytes: file.size, formatId: 'wav' })
    const completed = intent({ id: 'done-id', status: 'COMPLETED' })
    const api = apiFor(completed)
    const events: UploadProgress[] = []

    const result = await uploadMediaFile({
      file,
      formats,
      api,
      onProgress: (event) => events.push(event),
    })

    expect(result.status).toBe('COMPLETED')
    expect(api.createIntent).not.toHaveBeenCalled()
    expect(api.putWithProgress).not.toHaveBeenCalled()
    expect(api.completeUpload).not.toHaveBeenCalled()
    expect(events.at(-1)?.stage).toBe('done')
    expect(window.localStorage.length).toBe(0)
  })

  it('drops a corrupt session entry and starts fresh', async () => {
    window.localStorage.setItem(UPLOAD_SESSION_STORAGE_KEY, 'not-json')
    const api = apiFor(intent())

    const result = await uploadMediaFile({ file: mediaFile('voice.wav'), formats, api })

    expect(api.createIntent).toHaveBeenCalledTimes(1)
    expect(result.status).toBe('COMPLETED')
    expect(window.localStorage.length).toBe(0)
  })

  it('starts a new intent when the stored session was aborted on the server', async () => {
    const file = mediaFile('voice.wav')
    seedSession({
      uploadId: 'aborted-id',
      filename: file.name,
      sizeBytes: file.size,
      formatId: 'wav',
    })
    const api = apiFor(intent({ id: 'aborted-id', status: 'ABORTED', uploadUrl: null }))
    vi.mocked(api.createIntent).mockImplementation(async () =>
      intent({ id: 'fresh-id', status: 'INTENT_CREATED' }),
    )

    const result = await uploadMediaFile({ file, formats, api })

    expect(api.getUpload).toHaveBeenCalledWith('aborted-id')
    expect(api.createIntent).toHaveBeenCalledTimes(1)
    expect(api.completeUpload).toHaveBeenCalledWith('fresh-id')
    expect(result.status).toBe('COMPLETED')
  })

  it('starts a fresh intent when the persisted session has expired', async () => {
    const file = mediaFile('voice.wav')
    seedSession({
      uploadId: 'expired-id',
      filename: file.name,
      sizeBytes: file.size,
      formatId: 'wav',
    })
    const api = apiFor(intent({ id: 'expired-id', status: 'INTENT_CREATED' }))
    vi.mocked(api.getUpload).mockRejectedValue(new UploadApiError(410, 'Upload intent has expired'))
    vi.mocked(api.createIntent).mockImplementation(async () =>
      intent({ id: 'fresh-id', status: 'INTENT_CREATED' }),
    )
    vi.mocked(api.completeUpload).mockImplementation(async () =>
      intent({ id: 'fresh-id', status: 'COMPLETED' }),
    )

    const result = await uploadMediaFile({ file, formats, api })

    expect(api.createIntent).toHaveBeenCalledTimes(1)
    expect(api.completeUpload).toHaveBeenCalledWith('fresh-id')
    expect(result.id).toBe('fresh-id')
  })

  it('emits a failed progress event before rejecting', async () => {
    const api = apiFor(intent())
    vi.mocked(api.createIntent).mockRejectedValue(new Error('gateway unavailable'))
    const events: UploadProgress[] = []

    await expect(
      uploadMediaFile({
        file: mediaFile('voice.wav'),
        formats,
        api,
        onProgress: (event) => events.push(event),
      }),
    ).rejects.toThrow('gateway unavailable')

    expect(events.at(-1)?.stage).toBe('failed')
    expect(window.localStorage.length).toBe(0)
  })
})
