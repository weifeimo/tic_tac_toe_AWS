import { sql } from "drizzle-orm";
import {
  pgTable,
  serial,
  integer,
  varchar,
  text,
  timestamp,
  uuid,
  boolean,
  jsonb,
  index,
  check,
} from "drizzle-orm/pg-core";

// -------------------------
// users
// -------------------------
export const users = pgTable("users", {
  id: serial("id").primaryKey(),

  username: varchar("username", { length: 50 })
    .notNull()
    .unique(),

  password: text("password").notNull(),

  createdAt: timestamp("created_at")
    .notNull()
    .defaultNow(),
});

// -------------------------
// sessions
// -------------------------
export const sessions = pgTable(
  "sessions",
  {
    id: uuid("id").primaryKey().defaultRandom(),

    userId: integer("user_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),

    expiresAt: timestamp("expires_at").notNull(),

    createdAt: timestamp("created_at")
      .notNull()
      .defaultNow(),
  },
  (table) => [
    index("idx_sessions_user_id").on(table.userId),
  ]
);

// -------------------------
// games：游戏记录表
// -------------------------
export const games = pgTable(
  "games",
  {
    gameId: uuid("game_id").primaryKey(),

    userId: integer("user_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),

    player: integer("player").notNull(),

    cells: jsonb("cells")
      .$type<number[]>()
      .notNull(),

    gameRunning: boolean("game_running").notNull(),

    winningPattern: jsonb("winning_pattern")
      .$type<number[] | null>(),
  },
  (table) => [
    index("idx_games_user_id").on(table.userId),
    check("games_cells_check", sql`jsonb_array_length(${table.cells}) = 9`),
    check("games_player_check", sql`${table.player} IN (0, 1)`),
    check(
      "games_winning_pattern_check",
      sql`${table.winningPattern} IS NULL OR jsonb_array_length(${table.winningPattern}) = 3`
    ),
  ]
);