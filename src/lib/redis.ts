import Redis from "ioredis";

const redisUrl = process.env.REDIS_URL ?? "redis://127.0.0.1:6379";

const globalForRedis = globalThis as unknown as {
  redisClient: Redis | undefined;
  redisPublisher: Redis | undefined;
};

function createRedisClient(): Redis {
  const client = new Redis(redisUrl, {
    maxRetriesPerRequest: 3,
    enableReadyCheck: true,
    lazyConnect: true,
  });
  client.on("error", () => {});
  return client;
}

export const redis = globalForRedis.redisClient ?? createRedisClient();

export const redisPublisher =
  globalForRedis.redisPublisher ?? createRedisClient();

if (process.env.NODE_ENV !== "production") {
  globalForRedis.redisClient = redis;
  globalForRedis.redisPublisher = redisPublisher;
}

export const OCCUPANCY_EVENTS_CHANNEL = "r13:occupancy:events";

export interface OccupancyDomainEvent {
  id: string;
  type:
    | "reservation.created"
    | "reservation.updated"
    | "arbitrage.executed"
    | "maintenance.blocked";
  roomId: string;
  timestamp: string;
  payload: Record<string, unknown>;
}

export async function publishOccupancyEvent(
  event: OccupancyDomainEvent
): Promise<number> {
  return redisPublisher.publish(
    OCCUPANCY_EVENTS_CHANNEL,
    JSON.stringify(event)
  );
}

export function createRedisSubscriber(): Redis {
  const subscriber = new Redis(redisUrl, {
    maxRetriesPerRequest: null,
    enableReadyCheck: true,
    lazyConnect: true,
  });
  subscriber.on("error", () => {});
  return subscriber;
}
