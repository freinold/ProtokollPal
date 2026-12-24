import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createVuetify } from 'vuetify'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'
import { describe, expect, it } from 'vitest'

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

describe('App shell', () => {
  it('renders navigation and every placeholder page', async () => {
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
      expect(wrapper.text()).toContain('no feature logic is implemented yet')
    }
  })
})
