<script setup lang="ts">
import { RouterView } from 'vue-router'

const navigation = [
  { label: 'Upload', to: '/upload' },
  { label: 'Transcripts', to: '/transcripts' },
  { label: 'Speaker Profiles', to: '/speaker-profiles' },
]
</script>

<template>
  <v-app>
    <v-app-bar>
      <v-app-bar-title>ProtokollPal</v-app-bar-title>
      <v-spacer />
      <nav aria-label="Main navigation" class="d-flex flex-wrap">
        <v-btn v-for="item in navigation" :key="item.to" :to="item.to" variant="text">
          {{ item.label }}
        </v-btn>
      </nav>
    </v-app-bar>

    <v-main>
      <v-container>
        <RouterView />
      </v-container>
    </v-main>
  </v-app>
</template>
