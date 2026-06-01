import type { UserPublic } from "@/client"

export const PERMISSIONS = {
  "users:list":      ["admin", "manager"],
  "users:create":    ["admin"],
  "users:update":    ["admin"],
  "users:delete":    ["admin"],
  "users:read_me":   ["admin", "manager", "member"],
  "users:update_me": ["admin", "manager", "member"],
  "metrics:read":    ["admin", "manager"],
} as const

export type Permission = keyof typeof PERMISSIONS

export const can = (
  user: UserPublic | undefined | null,
  perm: Permission,
): boolean => {
  if (!user) return false
  return (PERMISSIONS[perm] as readonly string[]).includes(user.role)
}
