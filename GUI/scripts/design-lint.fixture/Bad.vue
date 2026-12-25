<template>
  <div class="bad" aria-label="Fixed label">
    <p>Fixed text</p>
    <p>{{ fine }}</p>
  </div>
</template>

<script setup lang="ts">
const fine = 'a ' + String.fromCodePoint(0x61) + ' b'
</script>

<style scoped>
.bad {
  color: #ff0000;
  padding: 12px;
  font-weight: 700;
  opacity: 0.4;
  text-transform: uppercase;
  background: linear-gradient(red, blue);
  box-shadow: 0 0 var(--led-missing) var(--led-text);
  border-color: var(--led-focus);
}
</style>
