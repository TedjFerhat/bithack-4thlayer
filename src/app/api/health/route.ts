import { NextResponse } from "next/server";
import { pgClient } from "@/db";
import { redis } from "@/lib/redis";

interface ExtensionRow {
  extname: string;
}

export async function GET() {
  const startedAt = Date.now();

  let postgresConnected = false;
  let postgresLatencyMs = 0;
  let btreeGistEnabled = false;
  let pgcryptoEnabled = false;
  let postgresError: string | null = null;

  const pgStart = Date.now();
  try {
    await pgClient`SELECT 1`;
    const extensions = await pgClient<ExtensionRow[]>`
      SELECT extname
      FROM pg_extension
      WHERE extname IN ('btree_gist', 'pgcrypto')
    `;
    const names = new Set(extensions.map((row) => row.extname));
    btreeGistEnabled = names.has("btree_gist");
    pgcryptoEnabled = names.has("pgcrypto");
    postgresConnected = true;
    postgresLatencyMs = Date.now() - pgStart;
  } catch (error) {
    postgresLatencyMs = Date.now() - pgStart;
    postgresError =
      error instanceof Error ? error.message : "PostgreSQL connection failed";
  }

  let redisConnected = false;
  let redisLatencyMs = 0;
  let redisError: string | null = null;

  const redisStart = Date.now();
  try {
    const pong = await redis.ping();
    redisConnected = pong === "PONG";
    redisLatencyMs = Date.now() - redisStart;
  } catch (error) {
    redisLatencyMs = Date.now() - redisStart;
    redisError =
      error instanceof Error ? error.message : "Redis connection failed";
  }

  const healthy =
    postgresConnected && btreeGistEnabled && pgcryptoEnabled && redisConnected;

  return NextResponse.json(
    {
      status: healthy ? "ok" : "degraded",
      timestamp: new Date().toISOString(),
      totalLatencyMs: Date.now() - startedAt,
      services: {
        postgres: {
          connected: postgresConnected,
          latencyMs: postgresLatencyMs,
          extensions: {
            btree_gist: btreeGistEnabled,
            pgcrypto: pgcryptoEnabled,
          },
          error: postgresError,
        },
        redis: {
          connected: redisConnected,
          latencyMs: redisLatencyMs,
          error: redisError,
        },
      },
    },
    {
      status: healthy ? 200 : 503,
      headers: {
        "Cache-Control": "no-store",
      },
    }
  );
}
