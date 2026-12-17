import { useCallback, useEffect, useRef, useState } from "react";

export function cameraErrorMessage(error: unknown): string {
  if (!window.isSecureContext) return "The camera needs a secure connection. Open this site over HTTPS.";
  const name = error instanceof DOMException || error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "Camera permission denied. Allow camera access in your browser settings, then retry.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "No camera was found on this device.";
  if (name === "NotReadableError") return "The camera is being used by another app. Close it and retry.";
  return "The camera could not be started.";
}

/** Front camera stream bound to a <video>; stops when unmounted. */
export function useCamera() {
  const streamRef = useRef<MediaStream | null>(null);
  // The <video> can mount after the permission prompt resolves (screen
  // transitions), so attaching also happens when React assigns the ref.
  const [videoRef] = useState(() => {
    let element: HTMLVideoElement | null = null;
    return {
      get current() {
        return element;
      },
      set current(node: HTMLVideoElement | null) {
        element = node;
        if (node && streamRef.current && node.srcObject !== streamRef.current) {
          node.srcObject = streamRef.current;
          node.play()?.catch(() => {});
        }
      },
    };
  });
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const wanted = useRef(true);

  const stop = useCallback(() => {
    wanted.current = false;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setReady(false);
  }, []);

  const start = useCallback(async () => {
    wanted.current = true;
    setError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("unsupported");
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 960 } }, audio: false,
      });
      if (!wanted.current) return stream.getTracks().forEach((track) => track.stop());
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = stream;
      videoRef.current = videoRef.current; // attach if already mounted
      setReady(true);
    } catch (e) {
      setError(cameraErrorMessage(e));
    }
  }, [videoRef]);

  useEffect(() => stop, [stop]);

  return { videoRef, ready, error, start, stop };
}

/** JPEG of the current (unmirrored) frame, scaled down to at most maxWidth. */
export function grabFrame(video: HTMLVideoElement | null, maxWidth: number, quality = 0.92): Promise<Blob | null> {
  if (!video?.videoWidth) return Promise.resolve(null);
  const scale = Math.min(1, maxWidth / video.videoWidth);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(video.videoWidth * scale);
  canvas.height = Math.round(video.videoHeight * scale);
  canvas.getContext("2d")!.drawImage(video, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
}
