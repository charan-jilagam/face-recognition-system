import { useState } from "react";
import { Card, ErrorState, PageHeader, PageSkeleton } from "@/components/ui";
import { CalendarGrid, DayDetail, MonthPicker } from "@/components/ui/widgets";
import { get } from "@/lib/api";
import type { History } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { formatDate, percent, todayIST } from "@/lib/utils";

export default function CalendarPage() {
  const [month, setMonth] = useState(todayIST().slice(0, 7));
  const [selected, setSelected] = useState(todayIST());
  const { data, error, reload } = useQuery(() => get<History>("/attendance/history", { month }), [month]);
  const day = data?.days.find((d) => d.date === selected);

  return (
    <>
      <PageHeader title="Attendance calendar" subtitle={data ? `${percent(data.summary.percentage)} this month` : undefined} actions={<MonthPicker month={month} onChange={setMonth} />} />
      {error ? <ErrorState message={error} onRetry={reload} /> : !data ? <PageSkeleton /> : (
        <Card className="mx-auto max-w-xl space-y-4">
          <CalendarGrid days={data.days} selected={selected} onSelect={(d) => setSelected(d.date)} />
          {day && <div><p className="mb-2 text-sm font-bold">{formatDate(day.date)}</p><DayDetail day={day} /></div>}
        </Card>
      )}
    </>
  );
}
