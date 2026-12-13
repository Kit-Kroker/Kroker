<script setup lang="ts">
import ConnectedAgentsView from '../features/agents/ConnectedAgentsView.vue'
import FactoryView from '../features/factory/FactoryView.vue'
</script>

<template>
  <FactoryView>
    <template #connected-agents>
      <ConnectedAgentsView />
    </template>
  </FactoryView>
</template>
