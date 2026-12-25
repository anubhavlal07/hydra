"use client";

import { useState } from "react";

import {
  ApiError,
  endBlackout,
  getBlackouts,
  scheduleBlackout,
  startBlackout,
} from "@/lib/api";
import type { BlackoutState, BlackoutsResponse } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { DayPicker } from "./RuleGroups";
import TimeRange from "./TimeRange";
import { Badge, Button, ErrorNote, FieldHint, Group, Input, Row, RowBlock } from "./ui";

const QUICK = [
  { label: "15 minutes", minutes: 15 },
  { label: "1 hour", minutes: 60 },
  { label: "Until I end it", minutes: null },
];

const MAX_MINUTES = 7 * 24 * 60;

function moment(seconds: number, timeZone: string): string {
  return new Date(seconds * 1000).toLocaleString("en-GB", {
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  });
}

function summarise(item: BlackoutState | undefined, data: BlackoutsResponse): string {
  if (item?.active) {
    return item.until === null
      ? "Blacked out until you end it"
      : `Blacked out until ${moment(item.until, data.timezone)}`;
  }
  if (item?.scheduled) return `Scheduled ${item.when}`;
  return "Off";
}

export default function Blackout({ onUnauthorized }: { onUnauthorized: () => void }) {
  const { data, error, refresh } = useApi(getBlackouts, [], {
    pollMs: 30_000,
    onUnauthorized,
  });
  const [open, setOpen] = useState<string | null>(null);

  if (error) return <ErrorNote error={error} onRetry={refresh} />;
  if (!data) return null;

  const tags = [...new Set([...data.tags, ...data.blackouts.map((item) => item.tag)])].sort();

  return (
    <Group
      heading="Blackout"
      info="Refuses every name for all devices carrying a tag. Hydra's own addresses still resolve, and answers a device already holds last a little longer."
    >
      {tags.map((tag) => {
        const item = data.blackouts.find((entry) => entry.tag === tag);
        const reached = data.devices[tag] ?? [];
        return (
          <div key={tag}>
            <Row
              title={tag}
              secondary={summarise(item, data)}
              trailing={item?.active ? <Badge tone="danger">on</Badge> : undefined}
              chevron
              onClick={() => setOpen(open === tag ? null : tag)}
            />
            {open === tag && (
              <Panel
                tag={tag}
                item={item}
                reached={reached}
                data={data}
                onSaved={refresh}
                onUnauthorized={onUnauthorized}
              />
            )}
          </div>
        );
      })}

      {tags.length === 0 && (
        <RowBlock>
          <FieldHint>Tag a device first, then you can black out that tag here.</FieldHint>
        </RowBlock>
      )}
    </Group>
  );
}

function Panel({
  tag,
  item,
  reached,
  data,
  onSaved,
  onUnauthorized,
}: {
  tag: string;
  item: BlackoutState | undefined;
  reached: string[];
  data: BlackoutsResponse;
  onSaved: () => void;
  onUnauthorized: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState("");
  const [custom, setCustom] = useState("");
  const [days, setDays] = useState<number[]>(item?.days ?? []);
  const [hours, setHours] = useState({
    starts_at: item?.starts_at || "22:00",
    ends_at: item?.ends_at || "06:00",
  });
  const locked = busy || !data.editable;
  const minutes = Number(custom);
  const customReady = Number.isInteger(minutes) && minutes >= 1 && minutes <= MAX_MINUTES;

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setFailed("");
    try {
      await work();
      onSaved();
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) {
        onUnauthorized();
        return;
      }
      setFailed(cause instanceof Error ? cause.message : "That did not work");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="border-b border-line-subtle bg-sunken">
      <RowBlock>
        <FieldHint>
          {reached.length > 0 ? `Reaches ${reached.join(", ")}.` : "No device has this tag now."}
        </FieldHint>
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {item?.active ? (
            <Button variant="primary" disabled={locked} onClick={() => run(() => endBlackout(tag))}>
              End blackout
            </Button>
          ) : (
            <>
              {QUICK.map((choice) => (
                <Button
                  key={choice.label}
                  variant="danger"
                  disabled={locked}
                  onClick={() => run(() => startBlackout(tag, choice.minutes))}
                >
                  {choice.label}
                </Button>
              ))}
              <Input
                type="number"
                inputMode="numeric"
                min={1}
                max={MAX_MINUTES}
                value={custom}
                onChange={(event) => setCustom(event.target.value)}
                placeholder="Minutes"
                aria-label={`Custom minutes for ${tag}`}
                className="w-28"
              />
              <Button
                variant="danger"
                disabled={locked || !customReady}
                onClick={() => run(() => startBlackout(tag, minutes))}
              >
                Start
              </Button>
            </>
          )}
        </div>
        {failed && <ErrorNote error={failed} />}
      </RowBlock>

      <RowBlock className="flex flex-col gap-2">
        <span className="text-xs font-medium text-muted">Repeat every week</span>
        <DayPicker days={days} onChange={setDays} disabled={locked} />
        <FieldHint>{days.length === 0 ? "Every day." : "Only the days above."}</FieldHint>
        <TimeRange
          starts_at={hours.starts_at}
          ends_at={hours.ends_at}
          onChange={(starts_at, ends_at) => setHours({ starts_at, ends_at })}
          timezone={data.timezone}
          disabled={locked}
          hoursOnly
        />
        <div className="flex flex-wrap gap-1.5">
          <Button
            disabled={locked || hours.starts_at === hours.ends_at}
            onClick={() =>
              run(() => scheduleBlackout(tag, { days, ...hours }))
            }
          >
            Save schedule
          </Button>
          {item?.scheduled && (
            <Button
              variant="ghost"
              disabled={locked}
              onClick={() =>
                run(() => scheduleBlackout(tag, { days: [], starts_at: "", ends_at: "" }))
              }
            >
              Remove schedule
            </Button>
          )}
        </div>
      </RowBlock>
    </div>
  );
}
