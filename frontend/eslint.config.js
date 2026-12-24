import js from '@eslint/js';
import vueI18n from '@intlify/eslint-plugin-vue-i18n';
import vue from 'eslint-plugin-vue';
import a11y from 'eslint-plugin-vuejs-accessibility';
import globals from 'globals';
import tseslint from 'typescript-eslint';

const HTML_SINKS = ['innerHTML', 'outerHTML', 'insertAdjacentHTML'];

export default tseslint.config(
  { ignores: ['dist', 'coverage', 'node_modules', 'src/api/schema.d.ts'] },
  js.configs.recommended,
  tseslint.configs.strict,
  vue.configs['flat/recommended'],
  a11y.configs['flat/recommended'],
  vueI18n.configs['flat/base'],
  {
    files: ['**/*.vue'],
    languageOptions: { parserOptions: { parser: tseslint.parser } },
  },
  {
    files: ['src/**', 'share/**', 'offline/**', 'tests/**', 'public/**'],
    languageOptions: { globals: globals.browser },
    settings: { 'vue-i18n': { localeDir: ['src/locales/*.json', 'share/locales/*.json'] } },
    rules: {
      // Every visible text goes through the language files.
      '@intlify/vue-i18n/no-raw-text': [
        'error',
        {
          attributes: { '/.+/': ['aria-label', 'title', 'placeholder', 'alt', 'label'] },
          // The name of the application.
          ignoreText: ['slicebook'],
        },
      ],
      '@intlify/vue-i18n/no-missing-keys': 'error',
      '@intlify/vue-i18n/no-v-html': 'error',
      'vue/no-v-html': 'error',
      // One that is not imported shows nothing, and says nothing.
      'vue/no-undef-components': ['error', { ignorePatterns: ['RouterLink', 'RouterView'] }],
      // Values live in styles/tokens.css. A bound style is allowed for values known at run time.
      'vue/no-static-inline-styles': ['error', { allowBinding: false }],
      'vue/block-lang': ['error', { script: { lang: 'ts' } }],
      'vue/component-api-style': ['error', ['script-setup']],
      'no-console': 'error',
      'no-restricted-properties': [
        'error',
        ...HTML_SINKS.map((property) => ({ property, message: 'Build the DOM with components.' })),
      ],
      // Formatting is the editor's job (.editorconfig).
      'vue/max-attributes-per-line': 'off',
      'vue/singleline-html-element-content-newline': 'off',
      'vue/html-self-closing': ['error', { html: { void: 'always' } }],
      // Labels are tied to their control by id.
      'vuejs-accessibility/heading-has-content': ['error', { accessibleChildren: ['FileName'] }],
      'vuejs-accessibility/label-has-for': ['error', { required: { some: ['nesting', 'id'] } }],
    },
  },
  {
    // The gallery is a developer tool: it is never shipped and not translated.
    files: ['src/views/dev/**', 'tests/**'],
    rules: { '@intlify/vue-i18n/no-raw-text': 'off', '@intlify/vue-i18n/no-missing-keys': 'off' },
  },
  {
    files: ['scripts/**', '*.config.*'],
    languageOptions: { globals: globals.node },
  },
);
