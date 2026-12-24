import type { RouteRecordRaw } from 'vue-router'

import PlaceholderView from '@/views/PlaceholderView.vue'

export const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: '/upload',
  },
  {
    path: '/upload',
    name: 'upload',
    component: PlaceholderView,
    props: {
      title: 'Upload',
      description: 'Upload recordings for transcription.',
    },
  },
  {
    path: '/transcripts',
    name: 'transcripts',
    component: PlaceholderView,
    props: {
      title: 'Transcripts',
      description: 'Review and manage generated transcripts.',
    },
  },
  {
    path: '/speaker-profiles',
    name: 'speaker-profiles',
    component: PlaceholderView,
    props: {
      title: 'Speaker Profiles',
      description: 'Manage speaker identities across transcripts.',
    },
  },
]
