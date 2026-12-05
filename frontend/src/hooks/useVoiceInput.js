import { useState, useRef, useEffect, useCallback } from 'react';
import { chatService } from '../services/chatService';

function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function useVoiceInput({ onTranscript, onError }) {
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [interimText, setInterimText] = useState('');
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  const recognitionRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);
  const finalBufferRef = useRef('');
  const manualStopRef = useRef(false);

  const speechSupported = Boolean(getSpeechRecognitionCtor());
  const recorderSupported =
    typeof window !== 'undefined' &&
    Boolean(navigator?.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== 'undefined';

  const voiceSupported = speechSupported || recorderSupported;

  const stopTimer = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    setElapsedSeconds(0);
  }, []);

  const startTimer = useCallback(() => {
    stopTimer();
    timerRef.current = setInterval(() => {
      setElapsedSeconds((s) => s + 1);
    }, 1000);
  }, [stopTimer]);

  const cleanupMediaStream = useCallback(() => {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      stopTimer();
      try {
        recognitionRef.current?.abort?.();
      } catch (e) {}
      try {
        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
          mediaRecorderRef.current.stop();
        }
      } catch (e) {}
      cleanupMediaStream();
    };
  }, [cleanupMediaStream, stopTimer]);

  const startMediaRecorderFallback = useCallback(async () => {
    if (!recorderSupported) {
      onError?.('Voice recording is not supported in this browser.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      chunksRef.current = [];

      const preferredTypes = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'];
      const mimeType = preferredTypes.find((t) => MediaRecorder.isTypeSupported?.(t)) || '';
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (evt) => {
        if (evt.data && evt.data.size > 0) {
          chunksRef.current.push(evt.data);
        }
      };

      recorder.onstop = async () => {
        stopTimer();
        setListening(false);
        cleanupMediaStream();

        const blobType = recorder.mimeType || 'audio/webm';
        const audioBlob = new Blob(chunksRef.current, { type: blobType });
        chunksRef.current = [];

        if (audioBlob.size < 200) return;

        setTranscribing(true);
        try {
          const ext = blobType.includes('mp4') ? 'm4a' : blobType.includes('ogg') ? 'ogg' : 'webm';
          const transcript = await chatService.transcribeVoice(audioBlob, `voice_message.${ext}`);
          if (transcript?.trim()) {
            onTranscript?.(transcript.trim());
          } else {
            onError?.('Could not catch clear speech. Please try speaking again.');
          }
        } catch (err) {
          onError?.(err.response?.data?.detail || 'Failed to transcribe audio recording.');
        } finally {
          setTranscribing(false);
        }
      };

      recorder.start(250);
      setListening(true);
      startTimer();
    } catch (err) {
      cleanupMediaStream();
      setListening(false);
      stopTimer();
      if (err?.name === 'NotAllowedError' || err?.name === 'PermissionDeniedError') {
        onError?.('Microphone permission denied. Please enable mic access in browser settings.');
      } else {
        onError?.('Could not access microphone on this device.');
      }
    }
  }, [cleanupMediaStream, onError, onTranscript, recorderSupported, startTimer, stopTimer]);

  const startVoice = useCallback(async () => {
    if (listening || transcribing) return;

    if (!voiceSupported) {
      onError?.('Voice input is not supported in this browser.');
      return;
    }

    const SpeechCtor = getSpeechRecognitionCtor();
    if (!SpeechCtor) {
      await startMediaRecorderFallback();
      return;
    }

    try {
      const recognition = new SpeechCtor();
      recognitionRef.current = recognition;
      finalBufferRef.current = '';
      manualStopRef.current = false;

      recognition.lang = navigator.language || 'en-US';
      recognition.interimResults = true;
      recognition.continuous = true;

      recognition.onstart = () => {
        setListening(true);
        setInterimText('');
        startTimer();
      };

      recognition.onresult = (event) => {
        let interim = '';
        let newlyFinalized = '';
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const chunk = event.results[i][0]?.transcript || '';
          if (event.results[i].isFinal) {
            newlyFinalized += `${chunk} `;
          } else {
            interim += chunk;
          }
        }
        if (newlyFinalized.trim()) {
          finalBufferRef.current = `${finalBufferRef.current} ${newlyFinalized}`.trim();
          onTranscript?.(newlyFinalized.trim());
        }
        setInterimText(interim.trim());
      };

      recognition.onerror = async (event) => {
        const code = event?.error || '';
        stopTimer();
        setListening(false);
        setInterimText('');

        if (code === 'not-allowed' || code === 'service-not-allowed') {
          if (code === 'service-not-allowed' && recorderSupported) {
            await startMediaRecorderFallback();
            return;
          }
          onError?.('Microphone permission denied. Allow mic access in your browser to use voice input.');
        } else if (code === 'network' && recorderSupported) {
          await startMediaRecorderFallback();
        } else if (code === 'no-speech') {
          onError?.('No speech detected. Tap the mic and speak closer to your device.');
        } else if (code !== 'aborted') {
          onError?.('Voice recognition error. Please try again.');
        }
      };

      recognition.onend = () => {
        stopTimer();
        setListening(false);
        setInterimText('');
        recognitionRef.current = null;
      };

      recognition.start();
    } catch (err) {
      if (recorderSupported) {
        await startMediaRecorderFallback();
      } else {
        onError?.('Could not start voice recognition.');
      }
    }
  }, [
    listening,
    onError,
    onTranscript,
    recorderSupported,
    startMediaRecorderFallback,
    startTimer,
    stopTimer,
    transcribing,
    voiceSupported,
  ]);

  const stopVoice = useCallback(() => {
    manualStopRef.current = true;
    stopTimer();
    setInterimText('');

    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch (e) {}
    }

    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop();
      } catch (e) {}
    }
    setListening(false);
  }, [stopTimer]);

  const toggleVoice = useCallback(() => {
    if (listening) {
      stopVoice();
    } else {
      startVoice();
    }
  }, [listening, startVoice, stopVoice]);

  return {
    listening,
    transcribing,
    interimText,
    elapsedSeconds,
    voiceSupported,
    toggleVoice,
    stopVoice,
  };
}
