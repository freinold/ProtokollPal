import type { MediaFormat, UploadApi, UploadIntent, UploadProgress } from '@/api/uploads'
import { UploadApiError } from '@/api/uploads'

/** Matches the backend intent limit (2 GB, enforced again at completion). */
export const MAX_UPLOAD_SIZE_BYTES = 2_000_000_000

export const UPLOAD_SESSION_STORAGE_KEY = 'protokollpal.upload.session'

interface StoredUploadSession {
  uploadId: string
  filename: string
  sizeBytes: number
  formatId: string
}

export interface UploadMediaOptions {
  file: File
  formats: readonly MediaFormat[]
  api: UploadApi
  onProgress?: (progress: UploadProgress) => void
}

export function validateMediaFile(file: File, formats: readonly MediaFormat[]): MediaFormat {
  const extension = fileExtension(file.name)
  const format = formats.find((candidate) => candidate.extension.toLowerCase() === extension)
  if (!format) {
    const supported = formats.map((candidate) => candidate.extension).join(', ')
    throw new Error(`Unsupported media format "${file.name}". Supported extensions: ${supported}`)
  }
  if (file.size === 0) {
    throw new Error(`File "${file.name}" is empty.`)
  }
  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    throw new Error(`File "${file.name}" exceeds the maximum upload size of 2 GB.`)
  }
  return format
}

function fileExtension(filename: string): string {
  const dot = filename.lastIndexOf('.')
  if (dot <= 0 || dot === filename.length - 1) {
    return ''
  }
  return filename.slice(dot + 1).toLowerCase()
}

export function clearUploadSession(): void {
  window.localStorage.removeItem(UPLOAD_SESSION_STORAGE_KEY)
}

function readUploadSession(): StoredUploadSession | null {
  const raw = window.localStorage.getItem(UPLOAD_SESSION_STORAGE_KEY)
  if (raw === null) {
    return null
  }
  try {
    const parsed = JSON.parse(raw) as Partial<StoredUploadSession>
    if (
      typeof parsed.uploadId === 'string' &&
      typeof parsed.filename === 'string' &&
      typeof parsed.sizeBytes === 'number' &&
      typeof parsed.formatId === 'string'
    ) {
      return parsed as StoredUploadSession
    }
  } catch {
    // Corrupt entries are dropped below.
  }
  clearUploadSession()
  return null
}

function storeUploadSession(session: StoredUploadSession): void {
  window.localStorage.setItem(UPLOAD_SESSION_STORAGE_KEY, JSON.stringify(session))
}

/**
 * Validates and uploads one media file, resuming a previously failed multipart
 * upload from the server-listed parts when a matching session exists. The session
 * is persisted after intent creation, kept on failure, and cleared on completion.
 */
export async function uploadMediaFile(options: UploadMediaOptions): Promise<UploadIntent> {
  const { file, formats, api, onProgress } = options
  let activeUploadId: string | undefined
  let lastFraction = 0
  let lastBytesUploaded = 0

  const emit = (progress: UploadProgress) => {
    lastFraction = progress.fraction
    lastBytesUploaded = progress.bytesUploaded
    onProgress?.(progress)
  }

  try {
    emit({ stage: 'validating', fraction: 0, bytesUploaded: 0, totalBytes: file.size })
    const format = validateMediaFile(file, formats)

    emit({ stage: 'requesting', fraction: 0, bytesUploaded: 0, totalBytes: file.size })
    const intent = await resumeOrCreateIntent(format)
    activeUploadId = intent.id

    if (intent.status === 'COMPLETED') {
      clearUploadSession()
      emit({
        stage: 'done',
        fraction: 1,
        bytesUploaded: file.size,
        totalBytes: file.size,
        uploadId: intent.id,
      })
      return intent
    }

    if (intent.mode === 'SINGLE') {
      await uploadSingle(intent)
    } else {
      await uploadMultipart(intent)
    }

    emit({
      stage: 'completing',
      fraction: 1,
      bytesUploaded: file.size,
      totalBytes: file.size,
      uploadId: intent.id,
    })
    const completed = await api.completeUpload(intent.id)
    clearUploadSession()
    emit({
      stage: 'done',
      fraction: 1,
      bytesUploaded: file.size,
      totalBytes: file.size,
      uploadId: intent.id,
    })
    return completed
  } catch (error) {
    emit({
      stage: 'failed',
      fraction: lastFraction,
      bytesUploaded: lastBytesUploaded,
      totalBytes: file.size,
      uploadId: activeUploadId,
    })
    throw error
  }

  async function resumeOrCreateIntent(format: MediaFormat): Promise<UploadIntent> {
    const session = readUploadSession()
    if (session && session.filename === file.name && session.sizeBytes === file.size) {
      try {
        const existing = await api.getUpload(session.uploadId)
        if (existing.status === 'COMPLETED') {
          return existing
        }
        if (existing.status === 'INTENT_CREATED' || existing.status === 'UPLOADING') {
          return existing
        }
      } catch (error) {
        if (!(error instanceof UploadApiError) || error.status !== 410) {
          throw error
        }
      }
      // Expired and non-resumable uploads require a fresh intent.
      clearUploadSession()
    }
    const created = await api.createIntent({
      filename: file.name,
      sizeBytes: file.size,
      format: format.id,
    })
    storeUploadSession({
      uploadId: created.id,
      filename: file.name,
      sizeBytes: file.size,
      formatId: format.id,
    })
    return created
  }

  async function uploadSingle(intent: UploadIntent): Promise<void> {
    if (!intent.uploadUrl) {
      throw new Error(`Upload intent ${intent.id} did not include an upload URL.`)
    }
    await api.putWithProgress(intent.uploadUrl, file, (fraction) => {
      emit({
        stage: 'uploading',
        fraction,
        bytesUploaded: Math.round(fraction * file.size),
        totalBytes: file.size,
        uploadId: intent.id,
      })
    })
  }

  async function uploadMultipart(intent: UploadIntent): Promise<void> {
    const partSize = intent.partSizeBytes
    if (!partSize || partSize <= 0) {
      throw new Error(`Upload intent ${intent.id} did not include a valid part size.`)
    }
    const serverParts = new Set(intent.parts.map((part) => part.partNumber))
    let completedBytes = intent.parts.reduce((sum, part) => sum + part.size, 0)

    for (let partNumber = 1; partNumber <= intent.totalParts; partNumber += 1) {
      if (serverParts.has(partNumber)) {
        continue
      }
      const start = (partNumber - 1) * partSize
      const body = file.slice(start, Math.min(start + partSize, file.size))
      emit({
        stage: 'uploading',
        fraction: completedBytes / file.size,
        bytesUploaded: completedBytes,
        totalBytes: file.size,
        uploadId: intent.id,
        partNumber,
        totalParts: intent.totalParts,
      })
      const part = await api.createPartUpload(intent.id, partNumber)
      await api.putWithProgress(part.uploadUrl, body, (fraction) => {
        const partBytes = Math.round(fraction * body.size)
        emit({
          stage: 'uploading',
          fraction: (completedBytes + partBytes) / file.size,
          bytesUploaded: completedBytes + partBytes,
          totalBytes: file.size,
          uploadId: intent.id,
          partNumber,
          totalParts: intent.totalParts,
        })
      })
      completedBytes += body.size
    }
  }
}
