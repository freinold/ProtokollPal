<script setup lang="ts">
defineProps<{
  title: string
  description: string
}>()
</script>

<template>
  <v-card>
    <v-card-item>
      <v-card-title tag="h1">{{ title }}</v-card-title>
      <v-card-subtitle>{{ description }}</v-card-subtitle>
    </v-card-item>
    <v-card-text>
      <v-alert
        type="info"
        text="This placeholder is part of the application shell; no feature logic is implemented yet."
      />
    </v-card-text>
  </v-card>
</template>
