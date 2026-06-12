# Windows Snipping Tool / Game Bar MP4 Video Recovery Guide

This repository contains a comprehensive guide and diagnostic scripts to recover corrupted screen recordings (MP4/H.264) produced by **Windows Snipping Tool** or **Xbox Game Bar**. 

These files are typically corrupted when the recording process is force-closed, when the system hibernates, crashes, or runs out of battery before the file is finalized, leaving the video without a `moov` atom (metadata index).

---

## The Symptoms of Corruption

1. **Missing `moov` atom:** The video cannot be played by any media player (VLC, Windows Media Player) and shows a file size (e.g., several gigabytes) but zero duration.
2. **Grey screen / smearing:** Standard recovery tools like `untrunc` might succeed in extracting a file, but the video starts freezing, smearing, or displaying grey artifacts after 10–20 seconds.
3. **Severe block alignment corruption (smearing/junk screen):** The recovered video is complete gibberish, with lines of color and microblocks smeared horizontally or vertically.
4. **Variable Frame Rate (VFR) stuttering:** The recovered video plays, but with massive lag, stutter, or out-of-sync audio/video timing.

---

## Why Standard Recovery Fails (Root Causes)

### 1. The Missing `moov` Atom
MP4 files store their index, frame offsets, and timing information inside a metadata box called `moov`. This atom is written only when a recording is properly stopped and finalized. If the process is killed abruptly, all raw H.264 data is present in the file (inside the `mdat` box), but players don't know how to parse the frames.

### 2. Variable Frame Rate (VFR) & Dynamic PPS
Windows Snipping Tool uses variable frame rate encoding. To handle change in screen properties, the encoder periodically injects new **Picture Parameter Sets (PPS)** (e.g., `PPS 2`, `PPS 24`) throughout the recording. 
* **The Trap:** When you use a short (e.g., 10-second) reference video to repair a long corrupted file with `untrunc`, the reference video only contains the initial parameter headers (e.g., `PPS 0`). When `untrunc` attempts to rebuild the index past 20 seconds, the video stream starts referencing the dynamically injected PPS headers which do not exist in your reference video's header index. This results in the decoder falling back to a **grey screen or freezing**.

### 3. Resolution Mismatch & The SPS Alignment Trap
To fix the dynamic PPS issue, you might record a longer (e.g., 3-minute) reference video to capture more PPS headers. 
* **The Trap:** If you manually dragged a custom recording boundary for the corrupted video (e.g., `1808x1024`) but drag a slightly different box for the reference video (e.g., `1856x1018`), the **Sequence Parameter Set (SPS)** will specify the wrong resolution. 
* Applying a mismatched SPS misaligns all H.264 macroblocks, resulting in a **smeared, illegible visual screen** across the entire recovered output.

---

## Step-by-Step Recovery Workflow

### Step 1: Extract a Snippet of the Corrupted H.264 Stream
Before repairing, we need to extract a raw H.264 stream sample to determine its exact internal resolution.

Using FFmpeg:
```bash
ffmpeg -i corrupted_video.mp4 -vcodec copy -bsf:v h264_mp4toannexb raw_snippet.h264
```
*(You can stop this process after 5-10 seconds to get a small raw sample file).*

---

### Step 2: Brute-Force the Original Resolution
If you do not know the exact resolution of the screen capture, standard parsing will fail. H.264 macroblocks are grouped in $16 \times 16$ pixel units.

We use a Python script (`brute_force_resolution.py` located in this repo) to test candidate resolutions (multiples of 16) by dynamically generating SPS byte headers and piping them to FFmpeg. The candidate with the fewest/zero decoding errors (smallest stderr log size) is the correct resolution.

```bash
python brute_force_resolution.py raw_snippet.h264 --ffmpeg /path/to/ffmpeg
```

*Example Output:*
```
Testing 1520 resolution candidates...
...
Top 5 Candidate Resolutions:
 - 1808x1024: 0 bytes of ffmpeg logs
 - 1920x1080: 15420 bytes of ffmpeg logs
...
Best Guess: 1808x1024 (0 bytes of warnings/errors)
```

The script will automatically output a single frame `detected_frame.jpg` for you to visually verify the clarity of the image.

---

### Step 3: Create the "Frankenstein" Reference Video
Once you have the correct resolution (e.g., `1808x1024`) and a long reference video (e.g., `1856x1018` recorded for 3 minutes to capture all dynamic PPS headers), you must inject the correct SPS resolution into the reference video's metadata.

1. Locate the H.264 metadata box offsets inside the reference video using `find_offsets.py`:
   ```bash
   python find_offsets.py reference_long.mp4
   ```
   This will show the offset of the `avcC` atom.

2. Replace the SPS in the reference video with the brute-forced SPS using `patch_sps.py`. 
   
   *Example:*
   * **Old SPS (from reference file):** `274d002895a01e0089f97011...` (representing 1856x1018)
   * **New SPS (brute-forced):** `274d002895a01c4081feb808...` (representing 1808x1024)

   ```bash
   python patch_sps.py reference_long.mp4 reference_patched.mp4 --old-sps <OLD_HEX> --new-sps <NEW_HEX>
   ```

Now you have a "Frankenstein" reference video: it contains the correct SPS resolution (`1808x1024`) and all the necessary `PPS` headers from the 3-minute recording.

---

### Step 4: Run Untrunc to Repair the MP4 Container
Run the repaired reference video against the corrupted file using `untrunc` (use the `-s` flag to process sequentially and bypass timestamp errors):

```bash
untrunc -s reference_patched.mp4 corrupted_video.mp4
```

This generates `corrupted_video_fixed.mp4`.

---

### Step 5: Fix Variable Frame Rate Stuttering
While the video container is now fixed and the file opens in players, the VFR timestamps are likely broken, causing extreme lag or frozen pictures.

To rebuild the timestamps and generate a buttery smooth Constant Frame Rate (CFR) 30 FPS video:

1. **Extract raw stream:**
   ```bash
   ffmpeg -i corrupted_video_fixed.mp4 -an -vcodec copy -bsf:v h264_mp4toannexb raw_reconstructed.h264
   ```

2. **Remux with constant frame rate and merge back audio:**
   ```bash
   ffmpeg -fflags +genpts -r 30 -i raw_reconstructed.h264 -i corrupted_video_fixed.mp4 -map 0:v:0 -map 1:a:0? -c:v copy -c:a copy -movflags +faststart final_perfect_video.mp4
   ```

Your recovered video `final_perfect_video.mp4` will play flawlessly at a stable frame rate with audio perfectly aligned!

---

## Included Tools

* **[brute_force_resolution.py](brute_force_resolution.py):** Dynamically constructs SPS bitstreams and monitors FFmpeg decoder output to guess original screen recording dimensions.
* **[patch_sps.py](patch_sps.py):** Modifies metadata values in streams or containers via binary chunk patching.
* **[find_offsets.py](find_offsets.py):** Scans MP4 files to map out container box offsets (`moov`, `stsd`, `avcC`).

---

## License
MIT License. Feel free to share and modify to help others rescue their corrupted recordings!

---

## Search Tags / Hashtags
#videorecovery #untrunc #snippingtool #ffmpeg #h264 #sps #pps #mp4repair #windows-snipping-tool #screen-recording-repair #vfr-stutter-fix
