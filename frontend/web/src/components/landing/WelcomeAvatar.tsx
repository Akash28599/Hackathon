"use client";

import { useEffect, useRef, useState } from "react";
import { Play, Square } from "lucide-react";

/**
 * Hero presenter: shows the AI avatar still, and plays the welcome video with
 * sound when the visitor clicks. When it finishes (or is stopped) it returns
 * to the still first frame. Falls back to the still image if the video is missing.
 *
 * Video:              public/videos/metamate-welcome.mp4
 * Optional captions:  public/videos/metamate-welcome.vtt (WebVTT)
 */
const VIDEO_SRC = "/videos/metamate-welcome.mp4";
const CAPTIONS_SRC = "/videos/metamate-welcome.vtt";
const POSTER_SRC = "/images/metamate-welcome-poster.jpg";

// Absolute, so the box keeps one size: the poster (portrait) and the video (16:9) differ.
const MEDIA_CLASS = "absolute inset-0 w-full h-full object-cover object-[50%_15%]";

export function WelcomeAvatar() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [hasCaptions, setHasCaptions] = useState(false);

  // Only attach the captions track if the .vtt file has been added
  useEffect(() => {
    let cancelled = false;
    fetch(CAPTIONS_SRC, { method: "HEAD" })
      .then((res) => {
        if (!cancelled && res.ok) setHasCaptions(true);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  // A load error may have happened before hydration: read the element's state
  useEffect(() => {
    if (videoRef.current?.networkState === HTMLMediaElement.NETWORK_NO_SOURCE) {
      setFailed(true);
    }
  }, []);

  function startWelcome() {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = 0;
    video.muted = false;
    video
      .play()
      .then(() => setPlaying(true))
      .catch(() => setPlaying(false));
  }

  /** Stop speaking and return to the still first frame. */
  function backToStill() {
    const video = videoRef.current;
    if (video) {
      video.pause();
      video.currentTime = 0;
    }
    setPlaying(false);
  }

  if (failed) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={POSTER_SRC}
        alt="MetaMate Nigerian AI Sales Specialist on a live video call"
        className={MEDIA_CLASS}
      />
    );
  }

  return (
    <>
      <video
        ref={videoRef}
        className={MEDIA_CLASS}
        poster={POSTER_SRC}
        playsInline
        preload="auto"
        aria-label="MetaMate, an AI sales specialist, welcoming you to the website"
        onEnded={backToStill}
        onError={() => setFailed(true)}
      >
        <source src={VIDEO_SRC} type="video/mp4" onError={() => setFailed(true)} />
        {hasCaptions && (
          <track kind="captions" src={CAPTIONS_SRC} srcLang="en" label="English" default />
        )}
      </video>

      {/* Whole presenter area is clickable: start when still, stop while speaking.
          No z-index, so the hero's badge and call controls (rendered after) stay on top. */}
      <button
        type="button"
        onClick={playing ? backToStill : startWelcome}
        aria-label={playing ? "Stop MetaMate's welcome" : "Play MetaMate's welcome with sound"}
        className="absolute inset-0 cursor-pointer rounded-2xl focus-visible:outline-2 focus-visible:outline-offset-[-4px] focus-visible:outline-white"
      />

      <div className="absolute top-3 right-3 z-10">
        {playing ? (
          <button
            type="button"
            onClick={backToStill}
            aria-label="Stop welcome"
            className="inline-flex items-center gap-1.5 rounded-full bg-[#19172F]/75 border border-white/20 px-3 py-1.5 text-[11px] font-semibold text-white backdrop-blur-md hover:bg-[#19172F]/90 transition"
          >
            <Square className="h-3 w-3 fill-current" />
            Stop
          </button>
        ) : (
          <button
            type="button"
            onClick={startWelcome}
            className="relative inline-flex items-center gap-1.5 rounded-full bg-[#7138E8] border border-white/25 px-3 py-1.5 text-[11px] font-semibold text-white shadow-lg shadow-[#7138E8]/30 hover:bg-[#5B27C9] transition"
          >
            <span
              aria-hidden="true"
              className="absolute inset-0 rounded-full bg-[#7138E8] opacity-40 animate-ping motion-reduce:hidden"
            />
            <Play className="relative h-3 w-3 fill-current" />
            <span className="relative">Tap to hear MetaMate</span>
          </button>
        )}
      </div>
    </>
  );
}
