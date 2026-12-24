import { beforeEach, describe, expect, it, vi } from 'vitest'

import type {
  MediaFormat,
  UploadApi,
  UploadIntent,
  UploadProgress,
} from '@/api/uploads'
import {
  MAX_UPLOAD_SIZE_BYTES,
  uploadMediaFile,
  validateMediaFile,
} from '@/uploads/uploadMedia'

const wavFormat: MediaFormat = {
  id: 'wav',
  extension: 'wav',
  contentType: 'audio/wav',
  kind: 'AUDIO',
}

const mp4Format: MediaFormat = {
  id: 'mp4',
  extension: 'mp4',
  contentType: 'video/mp4',
  kind: 'VIDEO',
}

const formats = [wavFormat, mp4Format]

function mediaFile(name: string, contents = 'audio'): File {
  return new File([contents], name, { type: 'application/octet-stream' })
}

function fileWithSize(name: string, size: number): File {
  const file = mediaFile(name)
  Object.defineProperty(file, 'size', { value: size })
  return file
}

function intent(overrides: Partial<UploadIntent> = {}): UploadIntent {
  return {
    id: '7d4f36f4-92f2-4f48-9f3f-123456789abc',
    originalFilename: 'voice.wav',
    mediaFormat: 'wav',
    contentType: 'audio/wav',
    declaredSizeBytes: 12,
    mode: 'MULTIPART',
    partSizeBytes: 5,
    totalParts: 3,
    status: 'UPLOADING',
    expiresAt: '2026-12-25T22:00:00Z',
    uploadUrl: null,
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

beforeEach(() => {
  window.localStorage.clear()
})

describe('validateMediaFile', () => {
  it('accepts a registered extension without trusting the browser MIME type', () => {
    expect(validateMediaFile(mediaFile('voice.WAV'), formats)).toEqual(wavFormat)
  })

  it('rejects unsupported formats, empty files, and files over 2 GB', () => {
    expect(() => validateMediaFile(mediaFile('voice.txt'), formats)).toThrow(/unsupported/i)
    expect(() => validateMediaFile(fileWithSize('empty.wav', 0), formats)).toThrow(/empty/i)
    expect(() =>
      validateMediaFile(fileWithSize('large.wav', MAX_UPLOAD_SIZE_BYTES + 1), formats),
    ).toThrow(/2 GB/)
  })
})

describe('uploadMediaFile', () => {
  it('uploads a single file with progress, completes it, and clears the session', async () => {
    const file = mediaFile('voice.wav', '12 bytes')
    const single = intent({
      declaredSizeBytes: file.size,
      mode: 'SINGLE',
      partSizeBytes: null,
      totalParts: 1,
      uploadUrl: 'https://storage.example.invalid/single',
    })
    const api = apiFor(single)
    vi.mocked(api.putWithProgress).mockImplementation(async (_url, _body, onProgress) => {
      onProgress(0.5)
    })
    const events: UploadProgress[] = []

    const completed = await uploadMediaFile({
      file,
      formats,
      api,
      onProgress: (event) => events.push(event),
    })

    expect(api.createIntent).toHaveBeenCalledWith({
      filename: file.name,
      sizeBytes: file.size,
      format: 'wav',
    })
    expect(api.putWithProgress).toHaveBeenCalledWith(
      single.uploadUrl,
      file,
      expect.any(Function),
    )
    expect(api.completeUpload).toHaveBeenCalledWith(single.id)
    expect(completed.status).toBe('COMPLETED')
    expect(events.some((event) => event.stage === 'uploading' && event.fraction === 0.5)).toBe(true)
    expect(events.at(-1)?.stage).toBe('done')
    expect(window.localStorage.length).toBe(0)
  })

  it('resumes a multipart upload after a failed part and uploads only missing parts', async () => {
    const file = mediaFile('voice.wav', 'abcdefghijkl')
    const multipart = intent({ declaredSizeBytes: file.size })
    const firstApi = apiFor(multipart)
    vi.mocked(firstApi.putWithProgress)
      .mockResolvedValueOnce(undefined)
      .mockRejectedValueOnce(new Error('connection lost'))

    await expect(
      uploadMediaFile({ file, formats, api: firstApi }),
    ).rejects.toThrow('connection lost')
    expect(window.localStorage.length).toBe(1)
    expect(firstApi.completeUpload).not.toHaveBeenCalled()

    const resumed = intent({
      declaredSizeBytes: file.size,
      parts: [{ partNumber: 1, size: 5, eTag: '"first-part"' }],
    })
    const secondApi = apiFor(resumed)

    const completed = await uploadMediaFile({ file, formats, api: secondApi })

    expect(secondApi.createIntent).not.toHaveBeenCalled()
    expect(secondApi.createPartUpload).toHaveBeenCalledTimes(2)
    expect(secondApi.createPartUpload).toHaveBeenNthCalledWith(1, multipart.id, 2)
    expect(secondApi.createPartUpload).toHaveBeenNthCalledWith(2, multipart.id, 3)
    const uploadedBodies = vi.mocked(secondApi.putWithProgress).mock.calls.map((call) => call[1])
    expect(uploadedBodies.map((body) => body.size)).toEqual([5, 2])
    expect(secondApi.completeUpload).toHaveBeenCalledWith(multipart.id)
    expect(completed.status).toBe('COMPLETED')
    expect(window.localStorage.length).toBe(0)
  })
})
