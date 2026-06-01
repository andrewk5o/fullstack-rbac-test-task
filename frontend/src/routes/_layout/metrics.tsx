import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { ShieldOff } from "lucide-react"
import { Suspense } from "react"

import { MetricsService, UsersService } from "@/client"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"
import { can } from "@/lib/permissions"

function getMetricsQueryOptions() {
  return {
    queryFn: () => MetricsService.readMetrics(),
    queryKey: ["metrics"],
  }
}

export const Route = createFileRoute("/_layout/metrics")({
  component: Metrics,
  beforeLoad: async () => {
    const user = await UsersService.readUserMe()
    if (!can(user, "metrics:read")) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Metrics - FastAPI Template",
      },
    ],
  }),
})

function MetricCard({
  title,
  value,
}: {
  title: string
  value: number | string
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          {title}
        </CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-3xl font-bold">{value}</p>
      </CardContent>
    </Card>
  )
}

function MetricsContent() {
  const { data: metrics } = useSuspenseQuery(getMetricsQueryOptions())

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <MetricCard title="Total Users" value={metrics.total_users} />
      <MetricCard title="Total Items" value={metrics.total_items} />
      <MetricCard title="Items (Last 7 Days)" value={metrics.items_last_7_days} />
      <MetricCard
        title="Admin Users"
        value={metrics.users_by_role.admin ?? 0}
      />
      <MetricCard
        title="Manager Users"
        value={metrics.users_by_role.manager ?? 0}
      />
      <MetricCard
        title="Member Users"
        value={metrics.users_by_role.member ?? 0}
      />
    </div>
  )
}

function MetricsSkeleton() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {Array.from({ length: 6 }).map((_, i) => (
        <Card key={i}>
          <CardHeader className="pb-2">
            <Skeleton className="h-4 w-24" />
          </CardHeader>
          <CardContent>
            <Skeleton className="h-8 w-16" />
          </CardContent>
        </Card>
      ))}
    </div>
  )
}

function Metrics() {
  const { user: currentUser } = useAuth()

  if (!currentUser) {
    return null
  }

  if (!can(currentUser, "metrics:read")) {
    return (
      <div className="flex flex-col items-center justify-center py-24 gap-4">
        <ShieldOff className="h-12 w-12 text-muted-foreground" />
        <h2 className="text-xl font-semibold">Access Denied</h2>
        <p className="text-muted-foreground">
          You don't have permission to view this page.
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Metrics</h1>
        <p className="text-muted-foreground">
          System-wide usage statistics
        </p>
      </div>
      <Suspense fallback={<MetricsSkeleton />}>
        <MetricsContent />
      </Suspense>
    </div>
  )
}
