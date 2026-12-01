"""Generates dualdiffusion/ae_comparison.html from the folder tree dualdiffusion/ae_comparison/

Expected layout (numeric prefixes control ordering, underscores become spaces in names):

    dualdiffusion/ae_comparison/
        0_Some_Clip_Name/
            description.txt        (optional, shown under the clip title)
            0_Original.flac        (the first file is the reference; its waveform is drawn)
            1_Mine.flac
            2_Other_Autoencoder.flac
        1_Another_Clip/
            ...

Run from the repository root:  python dualdiffusion/make_ae_comparison.py
"""

import json
import os
import re

from urllib.parse import quote

source = "dualdiffusion/ae_comparison"
dest = "dualdiffusion/ae_comparison.html"
audio_exts = (".flac", ".wav", ".mp3", ".ogg", ".opus")


def sort_key(name: str) -> tuple:
    m = re.match(r"(\d+)_", name)
    return (int(m.group(1)) if m else 1 << 30, name.lower())

def display_name(name: str, strip_ext: bool = False) -> str:
    if strip_ext:
        name = os.path.splitext(name)[0]
    name = re.sub(r"^\d+_", "", name)
    return name.replace("_", " ")


url_prefix = os.path.basename(source)
clip_dirs = sorted((d for d in os.listdir(source) if os.path.isdir(os.path.join(source, d))), key=sort_key)
clips = []

for clip_dir in clip_dirs:
    files = sorted((f for f in os.listdir(os.path.join(source, clip_dir)) if f.lower().endswith(audio_exts)), key=sort_key)
    if len(files) < 2:
        print(f"Skipping '{clip_dir}': needs at least 2 audio files, found {len(files)}")
        continue

    desc_file = os.path.join(source, clip_dir, "description.txt")
    description = ""
    if os.path.isfile(desc_file):
        with open(desc_file, "r", encoding="utf-8") as f:
            description = f.read().strip()

    clips.append({
        "title": display_name(clip_dir),
        "subtitle": description,
        "versions": [{"name": display_name(f, strip_ext=True), "url": quote(f"{url_prefix}/{clip_dir}/{f}")} for f in files],
    })

print(f"Total clips: {len(clips)}\n")
for clip in clips:
    print(f"Clip: '{clip['title']}'")
    for v in clip["versions"]:
        print(f"  '{v['name']}': {v['url']}")

page_template = """<!DOCTYPE html>
<html lang="en">

<head>
    <meta charset="utf-8">
    <link rel="icon" type="image/png" href="../favicon.png">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Audio Autoencoder Comparison</title>
    <meta property="og:title" content="Audio Autoencoder Comparison"/>
    <meta name="description" content="Listening comparison of music reconstructions from open source audio autoencoders">
    <meta property="og:description" content="Listening comparison of music reconstructions from open source audio autoencoders"/>
    <meta property="og:type" content="website"/>
    <meta property="og:url" content="https://www.g-diffuser.com/dualdiffusion/ae_comparison.html"/>
    <meta name="author" content="Christopher Friesen">

    <link rel="stylesheet" href="../css.css">
    <link rel="stylesheet" href="ae_player.css">
    <style>
        body {
            font-family: 'Barlow', serif;
            background-color: #222;
            color: white;
            margin: 0;
            overflow-x: hidden;
        }
        a { color: violet; }
        a:hover { color: rgb(255, 168, 255); }
        .page {
            width: 100%;
            max-width: 112rem;
            margin: 0 auto;
            padding: 0 2rem;
            box-sizing: border-box;
        }
        .center-img {
            display: block;
            margin: 0 auto;
            max-width: 100%; /* Prevents overflow on small screens */
            height: auto;
        }
        .page h1 { font-size: 4rem; margin: 3rem 0 1rem; }
        .page p { color: #c8c8d0; max-width: 90ch; }
        .diagram-row { display: flex; align-items: flex-start; gap: 2rem; }
        .diagram-text { flex: 1; min-width: 0; }
        .diagram-row img { width: min(50%, 800px); height: auto; margin-left: auto; }
        @media (max-width: 640px) {
            .diagram-row { flex-direction: column; }
            .diagram-row img { width: 100%; }
        }
        footer { text-align: center; margin: 3rem 0; }
    </style>
</head>

<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-Y8JZFYW6V0"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
  gtag('config', 'G-Y8JZFYW6V0');
</script>

<body>
    <div class="page">
        <h1>Audio Autoencoder Comparison</h1>
        <p>
            Reconstructions of sample clips with q432 vs popular open source audio autoencoders.
            Press play (or click anywhere on a waveform) to start a clip, then click any version on the left to switch
            without interrupting playback. Click on the waveform to seek.
        </p>
        <p>
            Audio for a clip is only downloaded when you start playing it.
            <a href="index.html"><br>&larr; Back to Dual Diffusion</a>
        </p>

        <div id="players"></div>

        <footer style="text-align: left;"><a href="index.html">&larr; Back to Dual Diffusion</a></footer>
    </div>

    <script src="ae_player.js"></script>
    <script>
        AEPlayer.init(document.getElementById("players"), __CLIPS__);
    </script>

    <div class="page" id="about">
        <div class="diagram-row">
            <div class="diagram-text">
                <h1 style="padding-top: 1rem;">About q432</h1>
                <p>The q432 autoencoder consists of a spectrogram autoencoder that conditions a light-weight diffusion model, denoising the corresponding MDCT.</p>
                <p>Rather than a mel-scale spectrogram, q432 uses 4 special linear-scale spectrograms. These spectrograms have window functions that are
                complex linear combinations of the first 2 hermite functions, with coefficients that are not collinear in the complex plane.</p>
                <p>Together they are sufficient to uniquely determine determine the phase of the underlying signal up to a global phase factor, as proven in the paper:</p>
                <p>"Multi-Window STFT Phase Retrieval Lattice Uniqueness" (<a href="https://arxiv.org/pdf/2207.10620" target="_blank">https://arxiv.org/pdf/2207.10620</a>) by PHILIPP GROHS, LUKAS LIEHR, AND MARTIN RATHMAIR</p>
            </div>
            <img src="qpsd_flow.svg" alt="Flow diagram of Q-PSD transform" width="800" height="800">
        </div>

        <div class="diagram-row">
            <img src="waveform_comparison.png" style="padding-top: 2rem;"alt="Flow diagram of QPSD transform" width="800" height="800">
            <div class="diagram-text">
                <h1>Spectral Models and PSD</h1>
                <p>Some text here about the advantages and inherent limitations of PSD-based spectral models.</p>
                <p>Some more text</p>
                <p>Even more text</p>
            </div>
        </div>
        
        <div class="diagram-row">
            <div class="diagram-text">
                <h1>Latent Representations</h1>
                <p>Some text about the latent representations of the q432 autoencoder.</p>
                <p>32khz stereo audio, 250hz MDCT frame rate. 15hz latents with 24px * 8ch = 192 channels (21:1 vs critical audio, 192:1 vs input/output Q-PSD)</p>
                <p>Both models are fully convolutional with <a href="https://arxiv.org/abs/2312.02696", target="_blank">EDM2</a>-style weight normalization for efficient training with short crops, and fast inference.</p>
                <p>Blah blah 2D vs 1D blah blah equivariance blah blah</p>
            </div>
            <img src="q432_latents.png" alt="19 sample latents (45 seconds)" width="680px">
        </div>

        <div class="diagram-row">
            <div class="diagram-text">
                <h1>Training</h1>
                <p>Autoencoder (35M parameters) trained for 123540 steps on 2x 5090 GPUs over 8.5 days (4 second crops, 280 total batch size).</p>
                <p>Diffusion decoder (55M parameters) trained for N steps on 2x 5090 GPUs over N days (4 second crops, 384 total batch size).</p>
                <p>Customized Muon optimizer featuring <a href="https://arxiv.org/abs/2510.05491" target="_blank">Nor-Muon</a>, <a href="https://arxiv.org/abs/2609.09676" target="_blank">Muon-C</a>, and group-convolution-aware sub-matrix orthogonalization.</p>
            </div>
        </div>
    </div>
</body>
</html>
"""

# "</" is escaped so clip text can never terminate the script element
clips_json = json.dumps(clips, indent=4, ensure_ascii=False).replace("</", "<\\/")
html_str = page_template.replace("__CLIPS__", clips_json)

with open(dest, "w", encoding="utf-8") as f:
    f.write(html_str)

print(f"\nWrote '{dest}'")
