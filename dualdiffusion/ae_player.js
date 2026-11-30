/*
 * Autoencoder comparison player. Client-side only, no dependencies.
 *
 * Each player owns one clip with several versions (original, reconstructions).
 * Audio is fetched/decoded with the Web Audio API only when a clip is first
 * played, and only one clip is kept loaded at a time. Switching versions
 * restarts a source at the same offset with a tiny crossfade, so playback
 * continues without an audible gap.
 */
(function () {
    "use strict";

    const FADE = 0.006; // version-switch crossfade (seconds)
    const COLORS = ["#cfd3dc", "#ff7ad9", "#5ec8ff", "#ffb454", "#7ee787", "#b388ff", "#ff6b6b"];

    let audioCtx = null;
    let activePlayer = null;

    function getCtx() {
        if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        return audioCtx;
    }

    function fmt(t) {
        t = Math.max(0, t || 0);
        const m = Math.floor(t / 60), s = Math.floor(t % 60);
        return m + ":" + (s < 10 ? "0" : "") + s;
    }

    function el(tag, cls, parent) {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (parent) parent.appendChild(e);
        return e;
    }

    // decodeAudioData with both promise and legacy callback forms
    function decode(ctx, data) {
        return new Promise((resolve, reject) => {
            const p = ctx.decodeAudioData(data, resolve, reject);
            if (p && p.catch) p.catch(reject);
        });
    }

    class ClipPlayer {
        // clip: { title, subtitle?, versions: [{ name, url }] }
        constructor(container, clip) {
            this.clip = clip;
            this.versions = clip.versions;
            this.buffers = null;   // decoded AudioBuffers, same order as versions
            this.loading = null;   // in-flight load promise
            this.loadGen = 0;      // invalidates loads cancelled by unload()
            this.current = 0;
            this.playing = false;
            this.offset = 0;       // position (s) when not playing
            this.startedAt = 0;    // ctx time corresponding to position 0 while playing
            this.src = null;
            this.gain = null;
            this.peaks = null;
            this.raf = 0;
            this.duration = 0;
            this.pendingFrac = null;
            this.build(container);
        }

        build(container) {
            const root = this.root = el("div", "aep", container);
            const head = el("div", "aep-head", root);
            el("span", "aep-title", head).textContent = this.clip.title;
            if (this.clip.subtitle) el("span", "aep-sub", head).textContent = this.clip.subtitle;
            this.timeEl = el("span", "aep-time", head);

            const body = el("div", "aep-body", root);
            const side = this.side = el("div", "aep-versions", body);
            this.buttons = this.versions.map((v, i) => {
                const b = el("button", "aep-ver", side);
                b.type = "button";
                b.style.setProperty("--c", COLORS[i % COLORS.length]);
                b.innerHTML = '<i class="aep-dot"></i><span></span>';
                b.lastChild.textContent = v.name;
                b.addEventListener("click", () => this.select(i));
                return b;
            });

            const main = el("div", "aep-main", body);
            this.playBtn = el("button", "aep-play", main);
            this.playBtn.type = "button";
            this.playBtn.setAttribute("aria-label", "Play / pause");
            this.playBtn.innerHTML = '<svg viewBox="0 0 24 24"><path class="aep-i-play" d="M7 4.5v15l12-7.5z"/>' +
                '<path class="aep-i-pause" d="M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z"/></svg>';
            this.playBtn.addEventListener("click", () => this.toggle());

            const wave = this.waveBox = el("div", "aep-wave", main);
            this.canvas = el("canvas", "aep-canvas", wave);
            this.status = el("div", "aep-status", wave);
            this.status.textContent = "Click to load and play";
            this.ctx2d = this.canvas.getContext("2d");

            this.bindSeek();
            new ResizeObserver(() => this.draw()).observe(wave);
            this.highlight();
            this.draw();
        }

        bindSeek() {
            const c = this.canvas;
            let dragging = false;
            const fracAt = (e) => {
                const r = c.getBoundingClientRect();
                return Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
            };
            c.addEventListener("pointerdown", (e) => {
                e.preventDefault();
                if (!this.buffers) {
                    // Unloaded clip: load, then start at the clicked spot.
                    this.pendingFrac = fracAt(e);
                    this.play();
                    return;
                }
                dragging = true;
                c.setPointerCapture(e.pointerId);
                this.seek(fracAt(e) * this.duration);
            });
            c.addEventListener("pointermove", (e) => {
                if (dragging) this.seek(fracAt(e) * this.duration);
            });
            const end = () => { dragging = false; };
            c.addEventListener("pointerup", end);
            c.addEventListener("pointercancel", end);
        }

        highlight() {
            this.buttons.forEach((b, i) => b.classList.toggle("active", i === this.current));
            this.root.style.setProperty("--accent", COLORS[this.current % COLORS.length]);
        }

        // ---- loading -------------------------------------------------------

        load() {
            if (this.buffers) return Promise.resolve();
            if (this.loading) return this.loading;
            const ctx = getCtx();
            const gen = ++this.loadGen;
            let done = 0;
            const update = () => {
                this.status.textContent = "Loading " + done + " / " + this.versions.length + " versions…";
            };
            this.root.classList.add("loading");
            update();
            const abort = this.abort = new AbortController();
            this.loading = Promise.all(this.versions.map((v) =>
                fetch(v.url, { signal: abort.signal })
                    .then((r) => {
                        if (!r.ok) throw new Error(v.name + ": HTTP " + r.status);
                        return r.arrayBuffer();
                    })
                    .then((ab) => decode(ctx, ab))
                    .then((buf) => { done++; if (gen === this.loadGen) update(); return buf; })
            )).then((bufs) => {
                if (gen !== this.loadGen) return; // unloaded while loading
                this.buffers = bufs;
                this.duration = bufs[0].duration;
                this.computePeaks(bufs[0]);
                this.root.classList.remove("loading");
                this.status.textContent = "";
                this.loading = null;
                this.draw();
            }).catch((err) => {
                if (gen !== this.loadGen) return;
                this.loading = null;
                this.root.classList.remove("loading");
                this.status.textContent = "Failed to load audio (" + err.message + ")";
                throw err;
            });
            return this.loading;
        }

        unload() {
            this.stop();
            this.loadGen++;
            if (this.abort) this.abort.abort(); // cancel in-flight downloads
            this.abort = null;
            this.loading = null;
            this.buffers = null;
            this.peaks = null;
            this.duration = 0;
            this.offset = 0;
            this.pendingFrac = null;
            this.root.classList.remove("loading");
            this.status.textContent = "Click to load and play";
            this.updateUI();
            this.draw();
        }

        computePeaks(buf) {
            // Fixed-resolution min/max envelope (mono mix of all channels); resampled when drawn.
            const N = 2048, len = buf.length, step = len / N;
            const chans = [];
            for (let c = 0; c < buf.numberOfChannels; c++) chans.push(buf.getChannelData(c));
            const mins = new Float32Array(N), maxs = new Float32Array(N);
            const stride = Math.max(1, Math.floor(step / 256));
            for (let i = 0; i < N; i++) {
                const a = Math.floor(i * step), b = Math.min(len, Math.floor((i + 1) * step));
                let mn = 1, mx = -1;
                for (let j = a; j < b; j += stride) {
                    let s = 0;
                    for (let c = 0; c < chans.length; c++) s += chans[c][j];
                    s /= chans.length;
                    if (s < mn) mn = s;
                    if (s > mx) mx = s;
                }
                if (mn > mx) { mn = mx = 0; }
                mins[i] = mn; maxs[i] = mx;
            }
            this.peaks = { mins, maxs, N };
        }

        // ---- playback ------------------------------------------------------

        position() {
            if (!this.playing) return this.offset;
            return Math.min(this.duration, audioCtx.currentTime - this.startedAt);
        }

        // Start a source for the current version at `offset` seconds.
        startSource(offset) {
            const ctx = audioCtx;
            const src = ctx.createBufferSource();
            const gain = ctx.createGain();
            const buf = this.buffers[this.current];
            src.buffer = buf;
            src.connect(gain).connect(ctx.destination);
            const t = ctx.currentTime;
            gain.gain.setValueAtTime(0, t);
            gain.gain.linearRampToValueAtTime(1, t + FADE);
            src.start(t, Math.min(offset, Math.max(0, buf.duration - 0.001)));
            this.startedAt = t - offset;
            src.onended = () => {
                if (this.src === src) this.onEnded();
            };
            this.src = src;
            this.gain = gain;
        }

        // Fade out and stop a source shortly after "now".
        retire(src, gain) {
            if (!src) return;
            const t = audioCtx.currentTime;
            src.onended = null;
            try {
                gain.gain.cancelScheduledValues(t);
                gain.gain.setValueAtTime(gain.gain.value, t);
                gain.gain.linearRampToValueAtTime(0, t + FADE);
                src.stop(t + FADE + 0.005);
            } catch (e) { /* already stopped */ }
        }

        // Replace the running source with a new one at `pos` (seek / version switch).
        restartAt(pos) {
            const old = this.src, oldGain = this.gain;
            this.startSource(pos);
            this.retire(old, oldGain);
        }

        async play() {
            if (activePlayer && activePlayer !== this) activePlayer.unload();
            activePlayer = this;
            const ctx = getCtx();
            if (ctx.state === "suspended") ctx.resume();
            try { await this.load(); } catch (e) { return; }
            if (activePlayer !== this || !this.buffers || this.playing) return;
            if (ctx.state === "suspended") await ctx.resume();
            if (this.pendingFrac != null) {
                this.offset = this.pendingFrac * this.duration;
                this.pendingFrac = null;
            }
            if (this.offset >= this.duration - 0.01) this.offset = 0;
            this.startSource(this.offset);
            this.playing = true;
            this.updateUI();
            this.tick();
        }

        pause() {
            if (!this.playing) return;
            this.offset = this.position();
            this.stop();
            this.updateUI();
            this.draw();
        }

        stop() {
            if (this.src) this.retire(this.src, this.gain);
            this.src = this.gain = null;
            this.playing = false;
            cancelAnimationFrame(this.raf);
            this.updateUI();
        }

        toggle() {
            if (this.playing) this.pause(); else this.play();
        }

        onEnded() {
            this.stop();
            this.offset = 0;
            this.draw();
        }

        seek(t) {
            t = Math.min(Math.max(0, t), this.duration);
            if (this.playing) {
                this.restartAt(t);
            } else {
                this.offset = t;
                this.draw();
                this.updateUI();
            }
        }

        select(i) {
            if (i === this.current) return;
            this.current = i;
            this.highlight();
            if (this.playing) this.restartAt(this.position());
            this.draw();
        }

        tick() {
            cancelAnimationFrame(this.raf);
            const loop = () => {
                if (!this.playing) return;
                this.draw();
                this.updateUI();
                this.raf = requestAnimationFrame(loop);
            };
            this.raf = requestAnimationFrame(loop);
        }

        updateUI() {
            this.root.classList.toggle("playing", this.playing);
            const d = this.duration;
            this.timeEl.textContent = d ? fmt(this.position()) + " / " + fmt(d) : "";
        }

        // ---- rendering -----------------------------------------------------

        draw() {
            const c = this.canvas, wrap = this.waveBox;
            const dpr = window.devicePixelRatio || 1;
            const w = wrap.clientWidth, h = wrap.clientHeight;
            if (!w || !h) return;
            if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
                c.width = Math.round(w * dpr);
                c.height = Math.round(h * dpr);
            }
            const g = this.ctx2d;
            g.setTransform(dpr, 0, 0, dpr, 0, 0);
            g.clearRect(0, 0, w, h);

            const accent = COLORS[this.current % COLORS.length];
            const mid = h / 2;
            const px = this.duration ? this.position() / this.duration * w : 0;

            g.fillStyle = "rgba(255,255,255,0.08)";
            g.fillRect(0, Math.floor(mid), w, 1);

            if (this.peaks) {
                const { mins, maxs, N } = this.peaks;
                const bar = 3, gap = 1, n = Math.floor(w / (bar + gap));
                const amp = h * 0.46;
                for (let i = 0; i < n; i++) {
                    const a = Math.floor(i / n * N), b = Math.max(a + 1, Math.floor((i + 1) / n * N));
                    let mn = 0, mx = 0;
                    for (let j = a; j < b; j++) {
                        if (mins[j] < mn) mn = mins[j];
                        if (maxs[j] > mx) mx = maxs[j];
                    }
                    const x = i * (bar + gap);
                    const top = mid - Math.max(mx, 0.01) * amp, bot = mid - Math.min(mn, -0.01) * amp;
                    g.fillStyle = x < px ? accent : "rgba(255,255,255,0.28)";
                    g.fillRect(x, top, bar, bot - top);
                }
                // playhead
                g.save();
                g.shadowColor = accent;
                g.shadowBlur = 10;
                g.fillStyle = "#fff";
                g.fillRect(Math.min(w - 2, Math.max(0, px - 1)), 0, 2, h);
                g.restore();
            }
        }
    }

    function init(container, clips) {
        container.classList.add("aep-list");
        return clips.map((clip) => new ClipPlayer(container, clip));
    }

    document.addEventListener("keydown", (e) => {
        if (e.code === "Space" && activePlayer && !/^(BUTTON|INPUT|TEXTAREA|A)$/.test(e.target.tagName)) {
            e.preventDefault();
            activePlayer.toggle();
        }
    });

    window.AEPlayer = { init };
})();
