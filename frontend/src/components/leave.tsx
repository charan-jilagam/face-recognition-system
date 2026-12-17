import type { Leave } from "@/lib/types";
import { formatDate, titleCase } from "@/lib/utils";
import { Badge } from "./ui";

const TONE = { PENDING: "amber", APPROVED: "green", REJECTED: "red", CANCELLED: "grey" } as const;

export const LeaveBadge = ({ status }: { status: Leave["status"] }) => <Badge tone={TONE[status]}>{titleCase(status)}</Badge>;

export const leaveDates = (leave: Leave) =>
  leave.from === leave.to ? formatDate(leave.from) : `${formatDate(leave.from)} to ${formatDate(leave.to)} (${leave.days} days)`;
