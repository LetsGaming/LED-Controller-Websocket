import pluginVue from 'eslint-plugin-vue'
import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'

export default defineConfigWithVueTs(
  { ignores: ['dist/**'] },
  pluginVue.configs['flat/essential'],
  vueTsConfigs.recommended,
  { rules: { 'vue/multi-word-component-names': ['error', { ignores: ['Swatches'] }] } },
  // TODO(P5): remove this block once the existing code is fixed.
  {
    rules: {
      '@typescript-eslint/no-empty-object-type': 'off',
      '@typescript-eslint/no-explicit-any': 'off',
      '@typescript-eslint/no-wrapper-object-types': 'off',
      'vue/no-deprecated-slot-attribute': 'off',
      'vue/no-unused-components': 'off',
      'vue/no-use-v-if-with-v-for': 'off',
    },
  },
)
