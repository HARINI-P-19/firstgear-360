"use client";
import AccessibilityPanel from "@/components/AccessibilityPanel";
import { useAuth } from "@/components/auth";
import { Badge, Card, DataState, Empty, PageHeader } from "@/components/ui";
import { label } from "@/lib/api";
import { useApi } from "@/lib/useApi";

export default function SpecialCare() {
  const { user } = useAuth();
  const v = useApi<any>("/accessibility/my-vehicles");
  return (
    <div className="space-y-6">
      <PageHeader title="Special care & accessibility" subtitle="Ask for support with seating, pedals, steering, hearing, vision or anything else. Short height or a disability does not mean you cannot drive." />
      <Card title="My support profile">{user?.student_id ? <AccessibilityPanel studentId={user.student_id} role="STUDENT" /> : <Empty text="No student record is linked to this login." />}</Card>
      <Card title="Compatible school vehicles" subtitle="Vehicles whose adaptations a qualified professional has verified">
        <DataState {...v}>{(d) => !d.verified ? <Empty text="Compatible vehicles are listed once a qualified professional has verified your arrangements." /> :
          d.vehicles.length ? <div className="grid gap-3 sm:grid-cols-2">{d.vehicles.map((x: any) => (
            <div key={x.code} className="rounded-lg border border-slate-200 p-3 text-sm"><div className="font-medium text-navy-900">{x.make_model} · {x.code}</div>
              <div className="mt-1 text-xs text-slate-500">{label(x.vehicle_type)} · {label(x.transmission)}</div>
              <div className="mt-2 flex flex-wrap gap-1">{x.verified_adaptations.map((a: string) => <Badge key={a} value="VERIFIED" text={label(a)} />)}</div></div>))}</div>
            : <Empty text="No vehicle currently carries all of your verified adaptations. The office has been notified through your profile." />}</DataState>
      </Card>
    </div>
  );
}
