import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createVuetify } from 'vuetify'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { MediaFormat, UploadApi, UploadIntent } from '@/api/uploads'
import UploadView from '@/views/UploadView.vue'

const mocks = vi.hoisted(() => ({
  api: null as unknown as UploadApi,
  formats: [
    { id: 'wav', extension: 'wav', contentType: 'audio/wav', kind: 'AUDIO' },
    { id: 'mp4', extension: 'mp4', contentType: 'video/mp4', kind: 'VIDEO' },
  ] as MediaFormat[],
}))

vi.mock('@/api/uploads', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/uploads')>()
  return {
    ...actual,
    createUploadApi: () => mocks.api,
    listMediaFormats: () => Promise.resolve(mocks.formats),
  }
})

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

function mediaFile(name: string, contents = 'abcdefghijkl'): File {
  return new File([contents], name, { type: 'application/octet-stream' })
}

async function mountView(): Promise<VueWrapper> {
  const vuetify = createVuetify({ components, directives })
  const wrapper = mount(UploadView, { global: { plugins: [vuetify] } })
  await flushPromises()
  return wrapper
}

async function selectFile(wrapper: VueWrapper, file: File): Promise<void> {
  const input = wrapper.get('input[type="file"]')
  Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
  await input.trigger('change')
  await flushPromises()
}

function findButton(wrapper: VueWrapper, text: string) {
  return wrapper.findAll('button').find((button) => button.text() === text)
}

beforeEach(() => {
  window.localStorage.clear()
})

describe('UploadView', () => {
  it('loads formats and starts idle with a disabled upload action', async () => {
    mocks.api = apiFor(intent())
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Supported formats: WAV, MP4')
    expect(wrapper.get('input[type="file"]').attributes('accept')).toBe('.wav,.mp4')
    expect(findButton(wrapper, 'Upload')?.attributes('disabled')).toBeDefined()
    expect(wrapper.text()).not.toContain('Upload complete')
  })

  it('uploads a selected file and shows the done state', async () => {
    const single = intent({ declaredSizeBytes: 12 })
    mocks.api = apiFor(single)
    vi.mocked(mocks.api.putWithProgress).mockImplementation(async (_url, _body, onProgress) => {
      onProgress(0.5)
    })
    const wrapper = await mountView()
    await selectFile(wrapper, mediaFile('voice.wav'))

    await findButton(wrapper, 'Upload')?.trigger('click')
    await flushPromises()

    expect(mocks.api.createIntent).toHaveBeenCalledWith({
      filename: 'voice.wav',
      sizeBytes: 12,
      format: 'wav',
    })
    expect(mocks.api.completeUpload).toHaveBeenCalledWith(single.id)
    expect(wrapper.text()).toContain('Upload complete')
    expect(wrapper.text()).toContain(single.id)
    expect(window.localStorage.length).toBe(0)
  })

  it('shows a validation failure without contacting the backend', async () => {
    mocks.api = apiFor(intent())
    const wrapper = await mountView()
    await selectFile(wrapper, mediaFile('voice.txt'))

    await findButton(wrapper, 'Upload')?.trigger('click')
    await flushPromises()

    expect(mocks.api.createIntent).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Unsupported media format')
    expect(findButton(wrapper, 'Retry')).toBeDefined()
  })

  it('shows the failure and resumes the persisted session on retry', async () => {
    const single = intent({ declaredSizeBytes: 12 })
    const api = apiFor(single)
    vi.mocked(api.putWithProgress).mockRejectedValue(new Error('connection lost'))
    mocks.api = api
    const wrapper = await mountView()
    await selectFile(wrapper, mediaFile('voice.wav'))

    await findButton(wrapper, 'Upload')?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('connection lost')
    expect(findButton(wrapper, 'Retry')).toBeDefined()
    expect(window.localStorage.length).toBe(1)

    // The view keeps its api instance; reconfigure it to resume successfully.
    vi.mocked(api.putWithProgress).mockResolvedValue(undefined)
    vi.mocked(api.createIntent).mockClear()
    await findButton(wrapper, 'Retry')?.trigger('click')
    await flushPromises()

    expect(api.createIntent).not.toHaveBeenCalled()
    expect(api.getUpload).toHaveBeenCalledWith(single.id)
    expect(api.completeUpload).toHaveBeenCalledWith(single.id)
    expect(wrapper.text()).toContain('Upload complete')
    expect(window.localStorage.length).toBe(0)
  })

  it('offers multipart cancel while uploading and aborts the upload', async () => {
    const multipart = intent({
      declaredSizeBytes: 12,
      mode: 'MULTIPART',
      partSizeBytes: 5,
      totalParts: 3,
      uploadUrl: null,
    })
    const api = apiFor(multipart)
    vi.mocked(api.putWithProgress).mockImplementation(() => new Promise<void>(() => {}))
    mocks.api = api
    const wrapper = await mountView()
    await selectFile(wrapper, mediaFile('voice.wav'))

    await findButton(wrapper, 'Upload')?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Uploading')
    expect(wrapper.text()).toContain('part 1 of 3')
    const cancel = findButton(wrapper, 'Cancel upload')
    expect(cancel).toBeDefined()

    await cancel?.trigger('click')
    await flushPromises()

    expect(api.abortUpload).toHaveBeenCalledWith(multipart.id)
    expect(wrapper.text()).toContain('Upload canceled')
    expect(window.localStorage.length).toBe(0)
  })

  it('keeps the resumable session when canceling fails', async () => {
    const multipart = intent({
      declaredSizeBytes: 12,
      mode: 'MULTIPART',
      partSizeBytes: 5,
      totalParts: 3,
      uploadUrl: null,
    })
    const api = apiFor(multipart)
    vi.mocked(api.putWithProgress).mockImplementation(() => new Promise<void>(() => {}))
    vi.mocked(api.abortUpload).mockRejectedValue(new Error('abort failed'))
    mocks.api = api
    const wrapper = await mountView()
    await selectFile(wrapper, mediaFile('voice.wav'))
    await findButton(wrapper, 'Upload')?.trigger('click')
    await flushPromises()

    await findButton(wrapper, 'Cancel upload')?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('abort failed')
    expect(findButton(wrapper, 'Retry')).toBeDefined()
    expect(window.localStorage.length).toBe(1)
  })
})
