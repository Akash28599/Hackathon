"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import {
  LiveKitRoom,
  RoomAudioRenderer,
  VideoTrack,
  useDataChannel,
  useIsSpeaking,
  useRemoteParticipants,
  useTracks,
} from "@livekit/components-react";
import { Track, type RemoteParticipant } from "livekit-client";

/** Where the call stage wants the other people's tiles drawn (it renders this element). */
export const REMOTE_TILES_ID = "lk-remote-tiles";

function roleLabel(role: string): string {
  if (role === "team") return "Team";
  if (role === "prospect") return "Customer";
  return "Guest";
}

function RemotePersonTile({ participant }: { participant: RemoteParticipant }) {
  const speaking = useIsSpeaking(participant);
  const cameras = useTracks([Track.Source.Camera], { onlySubscribed: true });
  const camera = cameras.find((t) => t.participant.identity === participant.identity);
  const name = participant.name || participant.identity;
  const role = participant.attributes?.role || "participant";
  return (
    <div
      data-testid="remote-person-tile"
      className={`relative rounded-2xl overflow-hidden bg-gradient-to-br from-[#F8F5FF] via-white to-[#E9D5FF]/45 border min-h-[104px] h-28 lg:h-[120px] shrink-0 transition-all ${
        speaking
          ? "border-[#702CF5] ring-2 ring-[#702CF5]/25 shadow-[0_0_24px_rgba(112,44,245,0.2)]"
          : "border-[#E9D5FF]"
      }`}
    >
      {camera ? (
        <VideoTrack trackRef={camera} className="w-full h-full object-cover" />
      ) : (
        <div className="w-full h-full flex items-center justify-center">
          <div className="h-12 w-12 rounded-full bg-gradient-to-br from-[#FFD21F] to-[#F5A524] border-4 border-[#702CF5]/40 flex items-center justify-center font-bold text-[#171638]">
            {name.slice(0, 1).toUpperCase()}
          </div>
        </div>
      )}
      {speaking && (
        <span className="absolute top-3 left-3 h-2.5 w-2.5 rounded-full bg-[#702CF5] shadow-[0_0_10px_#702CF5] animate-pulse" />
      )}
      <div className="absolute bottom-2 left-2 px-2 py-0.5 rounded-md bg-white/95 border border-[#E9D5FF] text-[11px] font-semibold text-[#171638]">
        {name} ({roleLabel(role)})
      </div>
    </div>
  );
}

/** The other people in the room (teammate, customer), drawn into the call stage's rail. */
function RemotePeopleTiles() {
  const people = useRemoteParticipants().filter((p) => (p.attributes?.role || "") !== "agent");
  const [target, setTarget] = useState<HTMLElement | null>(null);
  useEffect(() => {
    // The stage switches layouts (face-to-face / product screen): follow the current slot.
    const find = () => {
      const el = document.getElementById(REMOTE_TILES_ID);
      setTarget((prev) => (prev === el ? prev : el));
    };
    find();
    const timer = setInterval(find, 600);
    return () => clearInterval(timer);
  }, []);
  if (!target || people.length === 0) return null;
  return createPortal(
    <>
      {people.map((p) => (
        <RemotePersonTile key={p.identity} participant={p} />
      ))}
    </>,
    target
  );
}

export interface LiveKitParticipantSummary {
  identity: string;
  name: string;
  role: string;
}

function RoomWatcher({
  onParticipants,
  onDataEvent,
  onScreenAvailable,
}: {
  onParticipants: (list: LiveKitParticipantSummary[]) => void;
  onDataEvent: (evt: Record<string, unknown>) => void;
  onScreenAvailable: (available: boolean) => void;
}) {
  const remoteParticipants = useRemoteParticipants();
  const screenTracks = useTracks([Track.Source.ScreenShare], { onlySubscribed: true });

  useDataChannel("metamate.events", (msg) => {
    try {
      const decoded = new TextDecoder().decode(msg.payload);
      onDataEvent(JSON.parse(decoded) as Record<string, unknown>);
    } catch {
      // ignore invalid JSON packet
    }
  });

  useEffect(() => {
    onParticipants(
      remoteParticipants.map((p) => ({
        identity: p.identity,
        name: p.name || p.identity,
        role: p.attributes?.role || "participant",
      }))
    );
  }, [remoteParticipants, onParticipants]);

  const primaryScreen =
    screenTracks.find((t) => t.publication?.trackName === "metamate-screen") ?? screenTracks[0];

  useEffect(() => {
    onScreenAvailable(Boolean(primaryScreen));
  }, [primaryScreen, onScreenAvailable]);

  if (!primaryScreen) return null;
  return (
    <div className="absolute inset-0 z-10 bg-[#F8F5FF]">
      <VideoTrack trackRef={primaryScreen} className="w-full h-full object-contain" />
    </div>
  );
}

export function LiveKitRoomBridge({
  serverUrl,
  token,
  audio,
  video,
  onParticipants,
  onDataEvent,
  onScreenAvailable,
  onConnected,
}: {
  serverUrl: string;
  token: string;
  audio: boolean;
  video: boolean;
  onParticipants: (list: LiveKitParticipantSummary[]) => void;
  onDataEvent: (evt: Record<string, unknown>) => void;
  onScreenAvailable: (available: boolean) => void;
  onConnected?: () => void;
}) {
  return (
    <LiveKitRoom
      serverUrl={serverUrl}
      token={token}
      connect={true}
      audio={audio}
      video={video}
      onConnected={onConnected}
      className="contents"
    >
      <RoomAudioRenderer />
      <RemotePeopleTiles />
      <RoomWatcher
        onParticipants={onParticipants}
        onDataEvent={onDataEvent}
        onScreenAvailable={onScreenAvailable}
      />
    </LiveKitRoom>
  );
}
