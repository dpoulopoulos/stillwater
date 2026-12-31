# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is enabled on this template. See [this documentation](https://react.dev/learn/react-compiler) for more information.

Note: This will impact Vite dev & build performances.
You can also try [the experimental native React Compiler support in plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react/README.md#rust-react-compiler) by using `compiler: true` in the plugin options instead of using the Babel plugin.

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])
```

You can also install [eslint-plugin-react-x](https://npmx.dev/package/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://npmx.dev/package/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])
```

## The API client

The frontend calls the data routes of the backend only through the client in `src/api`. A tool makes the client from `openapi.json`, the OpenAPI schema of the backend. The schema and the client are in Git, so a build of the frontend needs no Python.

The sign-in and the sign-out are not in the client. The browser must go to these routes, because each one answers with a redirect. For the sign-in, send the browser to `/api/auth/google/login`. For the sign-out, send a form with the `POST` method to `/api/auth/google/logout`.

Run this command after each change in the API of the backend, for example a new route or a changed model:

```bash
pnpm generate:api
```

The command first writes the schema with a script of the backend, so it needs uv. It needs no database and no `.env` file. Then it makes the client again. Commit the changed files together with the change in the backend.

Do not change `openapi.json` or the files in `src/api` by hand, because the command writes them again. ESLint and Prettier ignore them.

## Loading data

A component loads data from the backend with TanStack Query. The app has one query client, in `src/lib/query-client.ts`. The `Providers` component in `src/providers.tsx` puts the client around the app.

For each route, the API client has ready options for a query, in `src/api/@tanstack/react-query.gen.ts`. Give the options to `useQuery`:

```tsx
import { useQuery } from '@tanstack/react-query'

import { usersMeOptions } from '@/api/@tanstack/react-query.gen'

function UserName() {
  const { data, isPending, isError } = useQuery(usersMeOptions())

  if (isPending) return <p>Loading</p>
  if (isError) return <p>No user</p>
  return <p>{data.name}</p>
}
```

When a request fails, the error of the query is an `ApiError` from `src/lib/api-error.ts`. Its `status` is the status code of the answer, and its `body` is the body of the answer. The `status` is undefined when no answer came, for example with no network.

The app tries a failed query three more times, with a wait before each try. It does not try again after an answer with a 4xx status, for example a 401 when nobody is signed in. The component gets that error at once.

In a test, render such a component with `renderWithQueryClient` from `src/test/render.tsx`. Each call makes a new query client, so a test does not see the data of a different test. This client tries no query again, so a test sees each failure at once. Use `stubBackend` from `src/test/backend.ts` to give the backend a fixed answer. When the component sends more than one request, use `stubRoutes` from the same file. It gives one answer for each route:

```tsx
stubRoutes({
  'GET /api/v1/accounts': { body: [] },
  'POST /api/v1/accounts': { body: { detail: 'Not signed in' }, status: 401 },
})
```

A route can also be a function that makes a new answer for each request. An answer with no `body` has no body, as a 204 of the backend. A route that is not in the list answers 404.

## Components

The components in `src/components/ui` come from shadcn/ui. Add one with the shadcn CLI, and do not write it by hand:

```bash
pnpm exec shadcn add dialog
```

Then run `pnpm format`, because the CLI does not use the Prettier settings of this project.
