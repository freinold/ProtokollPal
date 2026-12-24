import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createVuetify } from 'vuetify'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App.vue'
import { routes } from '@/router/routes'

const pages = [
  { path: '/upload', title: 'Upload' },
  { path: '/transcripts', title: 'Transcripts' },
  { path: '/speaker-profiles', title: 'Speaker Profiles' },
] as const

async function mountApp() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes,
  })

  await router.push('/')
  await router.isReady()

  const vuetify = createVuetify({ components, directives })
  const wrapper = mount(App, {
    global: {
      plugins: [router, vuetify],
    },
  })

  return { router, wrapper }
}

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify([
          { id: 'wav', extension: 'wav', contentType: 'audio/wav', kind: 'AUDIO' },
          { id: 'mp4', extension: 'mp4', contentType: 'video/mp4', kind: 'VIDEO' },
        ]),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    ),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('App shell', () => {
  it('renders navigation and every page', async () => {
    const { router, wrapper } = await mountApp()

    expect(router.currentRoute.value.path).toBe('/upload')
    expect(wrapper.text()).toContain('ProtokollPal')

    for (const page of pages) {
      const link = wrapper.get(`nav[aria-label="Main navigation"] a[href="${page.path}"]`)
      expect(link.text()).toContain(page.title)

      if (router.currentRoute.value.path !== page.path) {
        await router.push(page.path)
        await nextTick()
      }

      expect(wrapper.get('h1').text()).toBe(page.title)

      if (page.path === '/upload') {
        await flushPromises()
        expect(wrapper.find('input[type="file"]').exists()).toBe(true)
        expect(wrapper.text()).toContain('Supported formats')
        expect(wrapper.text()).not.toContain('no feature logic is implemented yet')
      } else {
        expect(wrapper.text()).toContain('no feature logic is implemented yet')
      }
    }
  })
})
