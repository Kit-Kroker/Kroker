<script setup lang="ts">
// Automations with the agent builder composed in: features never import each
// other, so the app joins them.
import AgentBuilderModal from '../features/factory/AgentBuilderModal.vue'
import AutomationsView from '../features/automations/AutomationsView.vue'
import { useAuthStore } from './auth.store'

const auth = useAuthStore()
</script>

<template>
  <AutomationsView>
    <template #builder="{ open, close, created }">
      <AgentBuilderModal
        :open="open"
        mode="automation"
        :project-id="auth.selectedProjectId"
        @close="close"
        @created="created"
      />
    </template>
  </AutomationsView>
</template>
