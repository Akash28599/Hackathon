"use client";

import { useEffect } from "react";
import {
  LiveKitRoom,
  RoomAudioRenderer,
  VideoTrack,
  useDataChannel,
  useRemoteParticipants,
  useTracks,
} from "@livekit/components-react";
import { Track } from "livekit-client";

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
      <RoomWatcher
        onParticipants={onParticipants}
        onDataEvent={onDataEvent}
        onScreenAvailable={onScreenAvailable}
      />
    </LiveKitRoom>
  );
}
