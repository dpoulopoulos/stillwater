import { defineConfig } from '@hey-api/openapi-ts'

// The tool makes the API client from the OpenAPI schema of the backend.
// `pnpm generate:api` writes the schema and the client again.
export default defineConfig({
  // A script of the backend writes this file.
  input: './openapi.json',
  // The tool empties this folder before it writes, so no other file can be there.
  output: './src/api',
  // For each route, the plugin makes ready options for TanStack Query. It needs the
  // types and the functions of the client, so the tool makes these too.
  plugins: ['@tanstack/react-query'],
})
