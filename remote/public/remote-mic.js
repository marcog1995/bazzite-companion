// Shared Remote Microphone controller (Opus via WebCodecs with PCM16 fallback).
// Uses the OS-selected input device automatically — never specifies deviceId.
const SAMPLE_RATE = 48000;
const FRAME_SAMPLES = 480; // 10 ms at 48 kHz
const FRAME_PCM16 = 0x02;
const FRAME_OPUS = 0x06;
const SUBPROTOCOL = 'bcm-remote-mic-v1';
const RECONNECT_DELAYS = [1000, 2000, 4000, 8000];
const RECOVERY_MAX_ATTEMPTS = 3;
const RECOVERY_DEBOUNCE_MS = 400;
const TRACK_MUTE_RECOVERY_MS = 1200;
const CALLBACK_STALL_MS = 2200;

function packetHeader(kind, seq) {
  const buf = new ArrayBuffer(13);
  const view = new DataView(buf);
  view.setUint8(0, kind);
  view.setUint32(1, seq >>> 0, true);
  view.setFloat64(5, Date.now(), true);
  return buf;
}

function makeBinaryFrame(kind, seq, payloadBytes) {
  const out = new Uint8Array(13 + payloadBytes.byteLength);
  out.set(new Uint8Array(packetHeader(kind, seq)), 0);
  out.set(payloadBytes, 13);
  return out.buffer;
}

export function remoteMicAvailable(pc, state) {
  if (!pc?.scopes?.includes('remote-mic') || !pc.endpoint?.startsWith('https://')) return false;
  const enabled = state?.componentEnabled || pc.snapshot?.componentEnabled;
  if (enabled?.['bcm-remote'] === false) return false;
  if (typeof state?.remoteMicReady === 'boolean') return state.remoteMicReady;
  return true;
}

export class RemoteMicController {
  constructor() {
    this.state = 'stopped'; // stopped | connecting | active | reconnecting | error
    this.muted = false;
    this.level = 0;
    this.origin = null; // 'standalone' | 'streaming' | null
    this.codec = null; // 'opus' | 'pcm16' | null
    this.inputSelected = false;
    this.error = '';
    this.desired = false;
    this.pc = null;
    this.streamingActive = () => false;
    this.generation = 0;
    this.attempt = 0;
    this.recoveryAttempts = 0;
    this.recovering = false;
    this.seq = 0;
    this.socket = null;
    this.stream = null;
    this.ctx = null;
    this.source = null;
    this.processor = null;
    this.encoder = null;
    this.opusReady = false;
    this.lastCallbackAt = 0;
    this.reconnectTimer = null;
    this.recoveryTimer = null;
    this.muteRecoveryTimer = null;
    this.watchdogTimer = null;
    this.heartbeatTimer = null;
    this.listeners = new Set();

    this._onDeviceChange = () => {
      if (!this.desired || !this.socket || this.socket.readyState !== WebSocket.OPEN) return;
      if(this.recovering || this.state !== 'active')return;
      clearTimeout(this.recoveryTimer);
      this.recoveryTimer = setTimeout(() => {
        this.recoveryTimer = null;
        if (!this.desired || this.socket?.readyState !== WebSocket.OPEN) return;
        const track = this.stream?.getAudioTracks?.()[0];
        const stalled = this.lastCallbackAt > 0 && (performance.now() - this.lastCallbackAt) > 900;
        if (!track || track.readyState !== 'live' || track.muted || stalled) {
          void this._recoverCapture('Audio route changed.');
        }
      }, RECOVERY_DEBOUNCE_MS);
    };

    this._onAudioSessionState = () => {
      if (!this.desired || !this.socket || this.socket.readyState !== WebSocket.OPEN) return;
      if (navigator.audioSession?.state === 'active') {
        const stalled = this.lastCallbackAt > 0 && (performance.now() - this.lastCallbackAt) > 1000;
        if (this.ctx?.state !== 'running' || stalled) {
          void this._recoverCapture('Audio session resumed.');
        }
      }
    };
  }

  subscribe(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  _emit() {
    const snap = this.snapshot();
    for (const fn of this.listeners) {
      try { fn(snap); } catch {}
    }
  }

  snapshot() {
    return {
      state: this.state,
      active: this.state === 'active' || this.state === 'connecting' || this.state === 'reconnecting',
      muted: this.muted,
      level: this.level,
      origin: this.origin,
      codec: this.codec,
      inputSelected: this.inputSelected,
      error: this.error,
      pcId: this.pc?.id || null,
    };
  }

  isActive() {
    return this.desired || this.state === 'active' || this.state === 'connecting' || this.state === 'reconnecting';
  }

  async start(pc, origin = 'standalone', { streamingActive } = {}) {
    if (!remoteMicAvailable(pc)) {
      this._fail('Remote Microphone needs HTTPS and permission for this device.');
      return false;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      this._fail('This browser does not support microphone capture.');
      return false;
    }
    if (typeof streamingActive === 'function') this.streamingActive = streamingActive;
    // Reuse an already active standalone session when starting streaming.
    if (this.desired && this.pc?.id === pc.id) {
      if (this.state === 'active' || this.state === 'connecting' || this.state === 'reconnecting') {
        if (origin === 'standalone') this.origin = 'standalone';
        this._emit();
        return true;
      }
    }
    this._clearTimers();
    this._teardownTransport();
    this.pc = pc;
    this.origin = origin;
    this.desired = true;
    this.muted = false;
    this.error = '';
    this.attempt = 0;
    this.recoveryAttempts = 0;
    this.recovering = false;
    this.inputSelected = false;
    this.level = 0;
    const gen = ++this.generation;
    this.state = 'connecting';
    this._emit();
    navigator.mediaDevices.addEventListener?.('devicechange', this._onDeviceChange);
    navigator.audioSession?.addEventListener?.('statechange', this._onAudioSessionState);
    return this._connect(gen);
  }

  stop(reason = '') {
    this.desired = false;
    this.generation++;
    this._clearTimers();
    this._teardownTransport();
    navigator.mediaDevices?.removeEventListener?.('devicechange', this._onDeviceChange);
    navigator.audioSession?.removeEventListener?.('statechange', this._onAudioSessionState);
    this.origin = null;
    this.muted = false;
    this.recovering = false;
    this.recoveryAttempts = 0;
    this.inputSelected = false;
    this.level = 0;
    this.pc = null;
    this.codec = null;
    this.lastCallbackAt = 0;
    this.state = reason ? 'error' : 'stopped';
    this.error = reason;
    this._restoreAudioSession();
    this._emit();
  }

  foreground() {
    if(!this.desired || this.state!=='active' || this.recovering)return;
    const track=this.stream?.getAudioTracks()[0];
    if(!track || track.muted || track.readyState!=='live' || this.ctx?.state!=='running')
      void this._recoverCapture('Resuming microphone.');
  }

  onStreamingStopped() {
    if (this.origin === 'streaming') this.stop();
    else if (this.state === 'active') this._restoreAudioSession();
  }

  toggleMute() {
    if (!this.desired) return;
    this.muted = !this.muted;
    if (this.muted) this.level = 0;
    if (this.socket?.readyState === WebSocket.OPEN) {
      try { this.socket.send(JSON.stringify({ type: 'mute', muted: this.muted })); } catch {}
    }
    this._emit();
  }

  _clearTimers() {
    clearTimeout(this.reconnectTimer);
    this.reconnectTimer = null;
    clearTimeout(this.recoveryTimer);
    this.recoveryTimer = null;
    clearTimeout(this.muteRecoveryTimer);
    this.muteRecoveryTimer = null;
    clearInterval(this.watchdogTimer);
    this.watchdogTimer = null;
    clearInterval(this.heartbeatTimer);
    this.heartbeatTimer = null;
  }

  _fail(message) {
    this.stop(message);
  }

  _restoreAudioSession() {
    if (!('audioSession' in navigator)) return;
    try {
      navigator.audioSession.type = this.desired ? 'play-and-record' : (this.streamingActive() ? 'playback' : 'auto');
    } catch {}
  }

  async _acquireStream(gen) {
    if ('audioSession' in navigator) {
      try { navigator.audioSession.type = 'auto'; } catch {}
    }
    // Always let the OS choose the active microphone (built-in, AirPods, headset, desktop default).
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        channelCount: 1,
        sampleRate: SAMPLE_RATE,
      },
      video: false,
    });
    if (gen !== this.generation || !this.desired) {
      stream.getTracks().forEach(t => t.stop());
      return null;
    }
    if ('audioSession' in navigator) {
      try { navigator.audioSession.type = 'play-and-record'; } catch {}
    }
    this._bindTrackEvents(gen, stream);
    return stream;
  }

  _bindTrackEvents(gen, stream) {
    const track = stream.getAudioTracks()[0];
    if (!track) return;
    track.addEventListener('ended', () => {
      if (gen !== this.generation || !this.desired || stream !== this.stream) return;
      this.level = 0;
      void this._recoverCapture('Microphone switched.');
    });
    track.addEventListener('mute', () => {
      if (gen !== this.generation || !this.desired || stream !== this.stream) return;
      this.level = 0;
      this._emit();
      clearTimeout(this.muteRecoveryTimer);
      this.muteRecoveryTimer = setTimeout(() => {
        if (gen !== this.generation || !this.desired || stream !== this.stream) return;
        const cur = this.stream?.getAudioTracks?.()[0];
        if (!cur || cur.muted || cur.readyState !== 'live') {
          void this._recoverCapture('Audio route changed.');
        }
      }, TRACK_MUTE_RECOVERY_MS);
    });
    track.addEventListener('unmute', () => {
      if (gen !== this.generation || stream !== this.stream) return;
      clearTimeout(this.muteRecoveryTimer);
      this.muteRecoveryTimer = null;
    });
  }

  async _recoverCapture(message) {
    if (!this.desired || this.recovering || this.state === 'connecting' || document.hidden) return;
    clearTimeout(this.recoveryTimer);
    this.recoveryTimer = null;
    const socket = this.socket;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      this._scheduleReconnect(message);
      return;
    }
    if (this.recoveryAttempts >= RECOVERY_MAX_ATTEMPTS) {
      this._fail('Microphone capture stopped after audio device change.');
      return;
    }
    this.recovering = true;
    this.recoveryAttempts++;
    const gen = this.generation;
    this.state = 'reconnecting';
    this.error = '';
    this.level = 0;
    this._emit();

    try {
      this._teardownCaptureOnly();
      const nextStream = await this._acquireStream(gen);
      if (!nextStream || gen !== this.generation || !this.desired || socket !== this.socket) {
        nextStream?.getTracks().forEach(track=>track.stop());
        return;
      }
      this.stream = nextStream;
      await this._startCapture(gen, socket);
      if (gen !== this.generation || !this.desired || socket !== this.socket) return;
      this.state = 'active';
      this.error = '';
      this._emit();
    } catch (err) {
      if (gen !== this.generation || !this.desired || socket !== this.socket) return;
      if (err?.name === 'NotAllowedError' || err?.name === 'NotFoundError') {
        this._fail('Microphone permission was denied or no microphone is available.');
        return;
      }
      clearTimeout(this.recoveryTimer);
      this.recoveryTimer = setTimeout(() => {
        this.recovering = false;
        if (gen === this.generation && this.desired) void this._recoverCapture(message);
      }, 900);
      return;
    } finally {
      if (!this.recoveryTimer) this.recovering = false;
    }
  }

  _startWatchdog(gen, socket) {
    clearInterval(this.watchdogTimer);
    this.watchdogTimer = setInterval(() => {
      if (!this.desired || gen !== this.generation || socket !== this.socket) return;
      if (this.state !== 'active' || this.recovering) return;
      if (typeof document !== 'undefined' && document.hidden) return;
      // Track callback cadence (runs even in complete user silence — zero false positives).
      if (this.lastCallbackAt > 0 && (performance.now() - this.lastCallbackAt) > CALLBACK_STALL_MS) {
        void this._recoverCapture('Microphone stream stalled.');
      }
    }, 1000);
  }

  async _connect(gen) {
    try {
      if (!this.stream || !this.stream.getAudioTracks().some(t => t.readyState === 'live')) {
        const stream = await this._acquireStream(gen);
        if (!stream || gen !== this.generation) return false;
        this.stream = stream;
      }

      const endpoint = new URL(this.pc.endpoint);
      endpoint.protocol = 'wss:';
      endpoint.pathname = '/bcm/v1/remote-mic-socket';
      endpoint.search = '';
      endpoint.hash = '';

      const socket = new WebSocket(endpoint.href, [
        SUBPROTOCOL,
        `bcm-auth.${this.pc.device}.${this.pc.token}`,
      ]);
      socket.binaryType = 'arraybuffer';
      this.socket = socket;

      let ready=false;
      await new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(Error('The PC did not confirm Remote Microphone.')), 10000);
        socket.addEventListener('message', event => {
          if (socket !== this.socket || typeof event.data !== 'string') return;
          try {
            const msg = JSON.parse(event.data);
            if (msg.type === 'ready') {
              clearTimeout(timer);
              ready=true;
              this.opusReady = msg.opus === true && typeof globalThis.AudioEncoder === 'function';
              this.inputSelected = msg.inputSelected === true;
              resolve();
            } else if (msg.type === 'mute-state') {
              this.muted = msg.muted === true;
              this._emit();
            }
          } catch {}
        });
        socket.addEventListener('close', event => {
          clearTimeout(timer);
          if (gen !== this.generation || socket !== this.socket) {
            reject(Error('Microphone stopped.'));
            return;
          }
          if (event.code === 1008 || event.code === 1003) {
            this._fail('Remote Microphone access was revoked or denied.');
            return;
          }
          if (!ready) {
            reject(Error('Could not connect Remote Microphone to the PC.'));
          } else if (this.desired) {
            this._scheduleReconnect('');
          }
        });
        socket.addEventListener('error', () => {
          clearTimeout(timer);
          reject(Error('Remote Microphone connection failed.'));
        });
      });

      if (gen !== this.generation || !this.desired) return false;
      await this._startCapture(gen, socket);
      if (gen !== this.generation || !this.desired || socket !== this.socket) return false;
      this.state = 'active';
      this.error = '';
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = setInterval(() => {
        if (this.socket?.readyState === WebSocket.OPEN) {
          try { this.socket.send(JSON.stringify({ type: 'keepalive' })); } catch {}
        }
      }, 10000);
      this._startWatchdog(gen, socket);
      if (this.muted && socket.readyState === WebSocket.OPEN) {
        try { socket.send(JSON.stringify({ type: 'mute', muted: true })); } catch {}
      }
      this._emit();
      return true;
    } catch (err) {
      if (gen !== this.generation || !this.desired) return false;
      const msg = err?.name === 'NotAllowedError'
        ? 'Microphone permission was denied by the browser.'
        : (err?.message || 'Could not start Remote Microphone.');
      if (err?.name === 'NotAllowedError' || err?.name === 'NotFoundError') {
        this._fail(msg);
        return false;
      }
      this._scheduleReconnect(msg);
      return false;
    }
  }

  _scheduleReconnect(message) {
    if (!this.desired) return;
    if (this.attempt >= RECONNECT_DELAYS.length) {
      this._fail(message || 'Remote Microphone disconnected.');
      return;
    }
    const delay = RECONNECT_DELAYS[this.attempt++];
    this.generation++;
    this._clearTimers();
    this.recovering = false;
    this._teardownTransport();
    this.state = 'reconnecting';
    this.error = message || '';
    this.level = 0;
    this._emit();
    const gen = this.generation;
    clearTimeout(this.reconnectTimer);
    this.reconnectTimer = setTimeout(() => {
      if (gen === this.generation && this.desired) void this._connect(gen);
    }, delay);
  }

  async _initOpusEncoder(socket) {
    if (!this.opusReady || typeof globalThis.AudioData !== 'function' || typeof globalThis.AudioEncoder !== 'function') return null;
    try {
      const config = {
        codec: 'opus',
        sampleRate: SAMPLE_RATE,
        numberOfChannels: 1,
        bitrate: 32000,
        opus: { frameDuration: 10000 },
      };
      const support = await AudioEncoder.isConfigSupported(config);
      if (!support.supported) return null;
      const encoder = new AudioEncoder({
        output: chunk => {
          if (this.encoder !== encoder || socket !== this.socket || socket.readyState !== WebSocket.OPEN || this.muted) return;
          if (socket.bufferedAmount > 32768) return; // bounded buffer: drop under congestion
          const bytes = new Uint8Array(chunk.byteLength);
          chunk.copyTo(bytes);
          try { socket.send(makeBinaryFrame(FRAME_OPUS, this.seq++, bytes)); } catch {}
        },
        error: () => {
          if (this.encoder === encoder) {
            this.encoder = null;
            this.codec = 'pcm16';
          }
        },
      });
      encoder.configure(config);
      return encoder;
    } catch {
      return null;
    }
  }

  async _startCapture(gen, socket) {
    const AudioCtx = globalThis.AudioContext || globalThis.webkitAudioContext;
    if (!this.ctx || this.ctx.state === 'closed') {
      this.ctx = new AudioCtx({ sampleRate: SAMPLE_RATE, latencyHint: 'interactive' });
      this.ctx.addEventListener?.('statechange', () => {
        if (!this.desired || gen !== this.generation) return;
        if (this.ctx?.state === 'suspended' || this.ctx?.state === 'interrupted') {
          void this.ctx.resume().catch(() => {});
          setTimeout(() => {
            if (this.desired && gen === this.generation && this.ctx && this.ctx.state !== 'running') {
              void this._recoverCapture('Audio context interrupted.');
            }
          }, 800);
        }
      });
    }
    if (this.ctx.state === 'suspended') await this.ctx.resume();
    if (gen !== this.generation || !this.desired) return;

    if (this.encoder) {
      try { this.encoder.close(); } catch {}
      this.encoder = null;
    }
    const encoder = await this._initOpusEncoder(socket);
    if(gen !== this.generation || socket !== this.socket || !this.desired){
      encoder?.close();
      return;
    }
    this.encoder = encoder;
    this.codec = this.encoder ? 'opus' : 'pcm16';

    if (this.processor) { try { this.processor.disconnect(); } catch {} }
    if (this.source) { try { this.source.disconnect(); } catch {} }

    this.lastCallbackAt = performance.now();
    this.source = this.ctx.createMediaStreamSource(this.stream);
    this.processor = this.ctx.createScriptProcessor(512, 1, 1);
    const pcmRing = new Int16Array(FRAME_SAMPLES);
    const f32Ring = new Float32Array(FRAME_SAMPLES);
    let idx = 0;
    let lastEmit = 0;
    let callbackCount = 0;

    const processor=this.processor;
    this.processor.onaudioprocess = event => {
      if (processor!==this.processor || !this.desired || gen !== this.generation || socket !== this.socket) return;
      const now = performance.now();
      this.lastCallbackAt = now;
      callbackCount++;
      if (callbackCount === 25) this.recoveryAttempts = this.attempt = 0; // sustained healthy flow resets budget
      if(this.muted){idx=0;return;}
      const input = event.inputBuffer.getChannelData(0);
      let sum = 0;
      for (let i = 0; i < input.length; i++) {
        const s = Math.max(-1, Math.min(1, input[i]));
        sum += s * s;
        pcmRing[idx] = s < 0 ? s * 32768 : s * 32767;
        f32Ring[idx] = s;
        idx++;
        if (idx === FRAME_SAMPLES) {
          idx = 0;
          if (socket.readyState === WebSocket.OPEN && socket.bufferedAmount <= 32768) {
            if (this.encoder && typeof globalThis.AudioData === 'function') {
              try {
                const frame = new AudioData({
                  format: 'f32',
                  sampleRate: SAMPLE_RATE,
                  numberOfFrames: FRAME_SAMPLES,
                  numberOfChannels: 1,
                  timestamp: now * 1000,
                  data: f32Ring.slice(),
                });
                try { if(this.encoder.encodeQueueSize < 4)this.encoder.encode(frame); }
                finally { frame.close(); }
              } catch {
                const bytes = new Uint8Array(pcmRing.buffer.slice(0));
                try { socket.send(makeBinaryFrame(FRAME_PCM16, this.seq++, bytes)); } catch {}
              }
            } else {
              const bytes = new Uint8Array(pcmRing.buffer.slice(0));
              try { socket.send(makeBinaryFrame(FRAME_PCM16, this.seq++, bytes)); } catch {}
            }
          }
        }
      }
      const nextLevel = Math.min(1, Math.sqrt(sum / input.length) * 3.0);
      if (now - lastEmit > 90) {
        lastEmit = now;
        this.level = nextLevel;
        this._emit();
      }
    };
    this.source.connect(this.processor);
    this.processor.connect(this.ctx.destination);
  }

  _teardownCaptureOnly() {
    clearTimeout(this.muteRecoveryTimer);
    this.muteRecoveryTimer = null;
    if (this.encoder) { try { this.encoder.close(); } catch {} this.encoder = null; }
    if (this.processor) { try { this.processor.disconnect(); } catch {} this.processor = null; }
    if (this.source) { try { this.source.disconnect(); } catch {} this.source = null; }
    if (this.stream) {
      this.stream.getTracks().forEach(t => t.stop());
      this.stream = null;
    }
    if (this.ctx) {
      try { this.ctx.close().catch(() => {}); } catch {}
      this.ctx = null;
    }
  }

  _teardownSocketOnly() {
    clearInterval(this.heartbeatTimer);
    this.heartbeatTimer = null;
    clearInterval(this.watchdogTimer);
    this.watchdogTimer = null;
    if (this.encoder) { try { this.encoder.close(); } catch {} this.encoder = null; }
    if (this.processor) { try { this.processor.disconnect(); } catch {} this.processor = null; }
    if (this.source) { try { this.source.disconnect(); } catch {} this.source = null; }
    if (this.socket) {
      const s = this.socket;
      this.socket = null;
      try { s.close(1000); } catch {}
    }
  }

  _teardownTransport() {
    this._teardownSocketOnly();
    this._teardownCaptureOnly();
  }
}

export const remoteMic = new RemoteMicController();
