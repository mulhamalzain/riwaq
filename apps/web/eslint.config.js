import js from '@eslint/js';
import i18next from 'eslint-plugin-i18next';
import reactHooks from 'eslint-plugin-react-hooks';
import globals from 'globals';
import tseslint from 'typescript-eslint';

// Physical-direction utilities break RTL; use logical ones (ms-, me-, ps-, pe-, start, end).
const PHYSICAL_DIRECTION = String.raw`\b-?(ml|mr|pl|pr|left|right|rounded-l|rounded-r|border-l|border-r)-`;

export default tseslint.config(
  { ignores: ['dist', 'coverage'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['src/**/*.{ts,tsx}'],
    languageOptions: { globals: globals.browser },
    plugins: { i18next, 'react-hooks': reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'i18next/no-literal-string': [
        'error',
        {
          mode: 'jsx-only',
          // Flag every Latin word, including single ones like "Save"; only digits and symbols pass.
          words: { exclude: [String.raw`[0-9\s!-/:-@[-\x60{-~×·•…–—]+`] },
          // Only attributes a user sees or hears; styling/variant props are not UI text.
          'jsx-attributes': {
            include: [
              'aria-label', 'aria-description', 'placeholder', 'alt', 'title',
              'label', 'text', 'hint', 'error', 'description', 'actionLabel',
              'confirmLabel', 'cancelLabel',
            ],
          },
        },
      ],
      'no-console': 'error',
      'no-restricted-syntax': [
        'error',
        {
          selector: `JSXAttribute[name.name='className'] Literal[value=/${PHYSICAL_DIRECTION}/]`,
          message: 'استخدم الخصائص المنطقية (ms/me/ps/pe/start/end) بدل left/right.',
        },
      ],
    },
  },
  {
    files: ['src/**/*.test.{ts,tsx}'],
    rules: { 'i18next/no-literal-string': 'off' },
  },
);
