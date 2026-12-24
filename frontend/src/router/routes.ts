import type { RouteRecordRaw } from 'vue-router'

import PlaceholderView from '@/views/PlaceholderView.vue'
import UploadView from '@/views/UploadView.vue'

export const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: '/upload',
  },
  {
    path: '/upload',
    name: 'upload',
    component: UploadView,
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
