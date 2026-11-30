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
        .page h1 { font-size: 4rem; margin: 3rem 0 1rem; }
        .page p { color: #c8c8d0; max-width: 90ch; }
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
            Reconstructions of the same music clips from my autoencoder and other recent open source audio autoencoders.
            Press play (or click anywhere on a waveform) to start a clip, then click any version on the left to switch
            to it without interrupting playback. Click or drag on the waveform to seek.
        </p>
        <p>
            Audio for a clip is only downloaded when you start playing it.
            <a href="index.html">&larr; Back to Dual Diffusion</a>
        </p>

        <div id="players"></div>

        <footer><a href="index.html">&larr; Back to Dual Diffusion</a></footer>
    </div>

    <script src="ae_player.js"></script>
    <script>
        AEPlayer.init(document.getElementById("players"), __CLIPS__);
    </script>
</body>
</html>
"""

# "</" is escaped so clip text can never terminate the script element
clips_json = json.dumps(clips, indent=4, ensure_ascii=False).replace("</", "<\\/")
html_str = page_template.replace("__CLIPS__", clips_json)

with open(dest, "w", encoding="utf-8") as f:
    f.write(html_str)

print(f"\nWrote '{dest}'")
