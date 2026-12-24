<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import type { MediaFormat, UploadProgress } from '@/api/uploads'
import { createUploadApi, listMediaFormats } from '@/api/uploads'
import { clearUploadSession, MAX_UPLOAD_SIZE_BYTES, uploadMediaFile } from '@/uploads/uploadMedia'

type UploadState = UploadProgress['stage'] | 'idle'

const api = createUploadApi()

const formats = ref<MediaFormat[]>([])
const formatsLoading = ref(true)
const formatsError = ref<string | null>(null)

const state = ref<UploadState>('idle')
const selectedFile = ref<File | null>(null)
const progress = ref<UploadProgress | null>(null)
const errorMessage = ref<string | null>(null)
const noticeMessage = ref<string | null>(null)
const completedUploadId = ref<string | null>(null)

// Monotonic token invalidating callbacks of superseded or canceled upload runs.
let activeRun = 0

onMounted(async () => {
  try {
    formats.value = await listMediaFormats()
  } catch (error) {
    formatsError.value = messageOf(error)
  } finally {
    formatsLoading.value = false
  }
})

const acceptAttribute = computed(() =>
  formats.value.map((format) => `.${format.extension}`).join(','),
)
const formatsHint = computed(
  () =>
    `Supported formats: ${formats.value.map((format) => format.extension.toUpperCase()).join(', ')}. ` +
    `Maximum size: ${MAX_UPLOAD_SIZE_BYTES / 1_000_000_000} GB.`,
)
const busy = computed(() =>
  ['validating', 'requesting', 'uploading', 'completing'].includes(state.value),
)
const progressPercent = computed(() => Math.round((progress.value?.fraction ?? 0) * 100))
const isMultipart = computed(() => (progress.value?.totalParts ?? 1) > 1)
const canCancel = computed(
  () => state.value === 'uploading' && isMultipart.value && Boolean(progress.value?.uploadId),
)
const stateMessage = computed(() => {
  switch (state.value) {
    case 'validating':
      return 'Validating file…'
    case 'requesting':
      return 'Requesting upload authorization…'
    case 'uploading':
      return 'Uploading…'
    case 'completing':
      return 'Completing upload…'
    default:
      return ''
  }
})

function onFileInput(model: File | File[] | null) {
  selectedFile.value = Array.isArray(model) ? (model[0] ?? null) : model
  if (state.value === 'done' || state.value === 'failed') {
    state.value = 'idle'
    progress.value = null
    errorMessage.value = null
    completedUploadId.value = null
  }
  noticeMessage.value = null
}

async function startUpload() {
  const file = selectedFile.value
  if (!file || busy.value) {
    return
  }
  const run = ++activeRun
  progress.value = null
  errorMessage.value = null
  noticeMessage.value = null
  completedUploadId.value = null

  try {
    const completed = await uploadMediaFile({
      file,
      formats: formats.value,
      api,
      onProgress: (event) => {
        if (run !== activeRun) {
          return
        }
        progress.value = event
        state.value = event.stage
      },
    })
    if (run !== activeRun) {
      return
    }
    state.value = 'done'
    completedUploadId.value = completed.id
  } catch (error) {
    if (run !== activeRun) {
      return
    }
    state.value = 'failed'
    errorMessage.value = messageOf(error)
  }
}

async function cancelUpload() {
  const uploadId = progress.value?.uploadId
  if (!uploadId || !canCancel.value) {
    return
  }
  activeRun += 1
  try {
    await api.abortUpload(uploadId)
    clearUploadSession()
    state.value = 'idle'
    progress.value = null
    noticeMessage.value = 'Upload canceled. You can start a new upload.'
  } catch (error) {
    state.value = 'failed'
    errorMessage.value = messageOf(error)
  }
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
</script>

<template>
  <v-card>
    <v-card-item>
      <v-card-title tag="h1">Upload</v-card-title>
      <v-card-subtitle>Upload recordings for transcription.</v-card-subtitle>
    </v-card-item>
    <v-card-text>
      <v-progress-linear
        v-if="formatsLoading"
        indeterminate
        aria-label="Loading supported formats"
      />
      <v-alert v-else-if="formatsError" type="error" :text="formatsError" />
      <template v-else>
        <v-file-input
          :model-value="selectedFile"
          label="Media file"
          :accept="acceptAttribute"
          :hint="formatsHint"
          :disabled="busy"
          persistent-hint
          show-size
          @update:model-value="onFileInput"
        />

        <v-alert v-if="noticeMessage" type="info" class="mt-4" :text="noticeMessage" />

        <div v-if="busy" class="mt-4">
          <p class="text-body-2 mb-2">{{ stateMessage }}</p>
          <v-progress-linear
            :indeterminate="state !== 'uploading'"
            :model-value="progressPercent"
            :aria-label="stateMessage"
          />
          <p v-if="state === 'uploading'" class="text-body-2 mt-2">
            {{ progressPercent }}%
            <span v-if="isMultipart">
              — part {{ progress?.partNumber }} of {{ progress?.totalParts }}
            </span>
          </p>
        </div>

        <v-alert v-if="state === 'done'" type="success" class="mt-4">
          Upload complete.
          <span v-if="completedUploadId">Upload ID: {{ completedUploadId }}</span>
        </v-alert>

        <v-alert v-if="state === 'failed'" type="error" class="mt-4" :text="errorMessage ?? ''" />

        <div class="d-flex flex-wrap ga-2 mt-4">
          <v-btn
            v-if="state !== 'failed'"
            color="primary"
            :disabled="!selectedFile || busy"
            :loading="busy"
            @click="startUpload"
          >
            Upload
          </v-btn>
          <v-btn v-else color="primary" @click="startUpload">Retry</v-btn>
          <v-btn v-if="canCancel" color="error" variant="outlined" @click="cancelUpload">
            Cancel upload
          </v-btn>
        </div>
      </template>
    </v-card-text>
  </v-card>
</template>
