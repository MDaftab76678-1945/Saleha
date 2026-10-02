import React, { useState, useEffect, useRef } from "react";
import { Mic, MicOff, X, Radio } from "lucide-react";

interface VoiceModalProps {
  isOpen: boolean;
  onClose: () => void;
  /** Called with the recognised text when you press "Use text". */
  onTranscript: (text: string) => void;
}

const BAR_COUNT = 14;

/**
 * Dictation. The bars are the real microphone level (Web Audio). Speech-to-text
 * uses the browser's SpeechRecognition when this window has it; when it does
 * not, the modal says so instead of pretending to listen.
 */
export function VoiceModal({ isOpen, onClose, onTranscript }: VoiceModalProps) {
  const [isMuted, setIsMuted] = useState(false);
  const [bars, setBars] = useState<number[]>(Array(BAR_COUNT).fill(4));
  const [transcript, setTranscript] = useState("");
  const [status, setStatus] = useState("Starting the microphone…");
  const [error, setError] = useState("");
  const streamRef = useRef<MediaStream | null>(null);
  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    if (!isOpen) return;
    let raf = 0;
    let ctx: AudioContext | null = null;
    let cancelled = false;
    setTranscript("");
    setError("");

    (async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (cancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
        streamRef.current = stream;
        ctx = new AudioContext();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 64;
        ctx.createMediaStreamSource(stream).connect(analyser);
        const data = new Uint8Array(analyser.frequencyBinCount);
        const tick = () => {
          analyser.getByteFrequencyData(data);
          setBars(Array.from({ length: BAR_COUNT }, (_, i) => Math.max(4, Math.round((data[i + 1] / 255) * 100))));
          raf = requestAnimationFrame(tick);
        };
        tick();
      } catch (err: any) {
        setError(`Microphone not available: ${err?.message || err}`);
      }

      const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (!SR) {
        setStatus("Speech-to-text is not available in this window. The bars show your microphone level only.");
        return;
      }
      const rec = new SR();
      rec.continuous = true;
      rec.interimResults = true;
      rec.onresult = (e: any) => {
        let text = "";
        for (let i = 0; i < e.results.length; i++) text += e.results[i][0].transcript;
        setTranscript(text.trim());
      };
      rec.onerror = (e: any) => setStatus(`Speech-to-text stopped: ${e.error}`);
      rec.onend = () => setStatus((s) => (s.startsWith("Listening") ? "Stopped listening." : s));
      try {
        rec.start();
        recognitionRef.current = rec;
        setStatus("Listening… speak now.");
      } catch (err: any) {
        setStatus(`Speech-to-text could not start: ${err?.message || err}`);
      }
    })();

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      recognitionRef.current?.stop?.();
      recognitionRef.current = null;
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
      ctx?.close();
    };
  }, [isOpen]);

  useEffect(() => {
    streamRef.current?.getAudioTracks().forEach((t) => { t.enabled = !isMuted; });
  }, [isMuted]);

  if (!isOpen) return null;

  return (
    <div className="palette-backdrop-overlay">
      <div className="voice-modal-card">
        <div className="voice-modal-header">
          <div className="voice-title-row">
            <Radio size={16} className="text-accent" />
            <span className="voice-modal-title">Dictate</span>
          </div>
          <button className="icon-action-btn" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="voice-modal-body">
          <div className="voice-waveform-container">
            {bars.map((height, idx) => (
              <div key={idx} className="wave-bar listening" style={{ height: `${isMuted ? 4 : height}%` }} />
            ))}
          </div>

          <div className="voice-status-pill">
            <span className="pulse-dot" />
            <span>{error || status}</span>
          </div>

          {transcript && <p className="voice-transcript">{transcript}</p>}
        </div>

        <div className="voice-modal-footer">
          <button className={`voice-mute-btn ${isMuted ? "muted" : ""}`} onClick={() => setIsMuted(!isMuted)}>
            {isMuted ? <MicOff size={16} /> : <Mic size={16} />}
            <span>{isMuted ? "Unmute" : "Mute"}</span>
          </button>

          <button
            className="action-btn-primary"
            disabled={!transcript}
            onClick={() => { onTranscript(transcript); onClose(); }}
          >
            Use text
          </button>
        </div>
      </div>
    </div>
  );
}
