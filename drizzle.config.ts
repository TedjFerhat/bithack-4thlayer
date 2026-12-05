import { defineConfig } from "drizzle-kit";

export default defineConfig({
  schema: "./src/db/schema/index.ts",
  out: "./src/db/migrations",
  dialect: "postgresql",
  dbCredentials: {
    url: process.env.DATABASE_URL ?? "postgresql://pui_ubma:pui_ubma_secret@127.0.0.1:15432/r13_patrimoine",
  },
  strict: true,
  verbose: true,
});
