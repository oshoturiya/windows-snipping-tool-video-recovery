#!/usr/bin/env python3
import subprocess
import os
import concurrent.futures
import argparse
import sys

def ue(val):
    """Calculate Exp-Golomb code representation for unsigned integer."""
    val_plus_1 = val + 1
    bits = bin(val_plus_1)[2:]
    leading_zeros = len(bits) - 1
    return '0' * leading_zeros + bits

def make_sps(w_mbs, h_mbs):
    """Constructs a custom H.264 SPS byte sequence for the given dimensions in macroblocks."""
    # VUI parameters suffix for standard screen recordings
    vui_suffix = (
        '01011100000001000100000000000000000000000000000001000000000000000000000000001111'
        '00111010000100000000000000100001001110010000000000000000001000010011011111101110'
        '11110111101111100000111011010000111000011001010100'
    )
    bits = (
        '00100111' + '01001101' + '00000000' + '00101000' + '1' + '00101' + '011' + '010' + '0' + 
        ue(w_mbs - 1) + ue(h_mbs - 1) + '1' + '1' + '1' + '1' + '1' + '1' + '1' + '1' + vui_suffix
    )
    pad_len = (8 - (len(bits) % 8)) % 8
    bits += '0' * pad_len
    sps_bytes = bytearray()
    for i in range(0, len(bits), 8):
        sps_bytes.append(int(bits[i:i+8], 2))
        
    # Apply emulation prevention bytes (0x03)
    emulation_sps = bytearray()
    i = 0
    while i < len(sps_bytes):
        if i >= 2 and sps_bytes[i-2] == 0 and sps_bytes[i-1] == 0 and sps_bytes[i] in [0, 1, 2, 3]:
            emulation_sps.append(3)
        emulation_sps.append(sps_bytes[i])
        i += 1
    return bytes(emulation_sps)

def test_resolution(w, h, raw_video_data, ffmpeg_path, pps):
    sps = make_sps(w // 16, h // 16)
    candidate = b'\x00\x00\x00\x01' + sps + pps + raw_video_data
    
    # Pipe data to ffmpeg to check decoding warnings/errors
    res = subprocess.run([
        ffmpeg_path, '-y', '-v', 'warning', 
        '-i', '-', 
        '-f', 'null', '-'
    ], input=candidate, capture_output=True)
    
    stderr_len = len(res.stderr)
    return (w, h, stderr_len)

def main():
    parser = argparse.ArgumentParser(
        description="Brute-force original dimensions of a corrupted H.264 stream using FFmpeg decoding errors."
    )
    parser.add_argument("raw_video", help="Path to raw H.264 video stream (e.g. extracted_video.h264)")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="Path to ffmpeg executable (default: 'ffmpeg')")
    parser.add_argument("--min-w", type=int, default=320, help="Minimum width to test (must be multiple of 16)")
    parser.add_argument("--max-w", type=int, default=2560, help="Maximum width to test (must be multiple of 16)")
    parser.add_argument("--min-h", type=int, default=240, help="Minimum height to test (must be multiple of 16)")
    parser.add_argument("--max-h", type=int, default=1440, help="Maximum height to test (must be multiple of 16)")
    parser.add_argument("--workers", type=int, default=12, help="Number of concurrent threads")
    parser.add_argument("--output-frame", default="detected_frame.jpg", help="Path to save the test decoded frame")
    
    args = parser.parse_args()
    
    if not os.path.exists(args.raw_video):
        print(f"Error: Raw video file not found at '{args.raw_video}'")
        sys.exit(1)
        
    # Test if ffmpeg is available
    try:
        subprocess.run([args.ffmpeg, "-version"], capture_output=True, check=True)
    except Exception:
        print(f"Error: FFmpeg executable not found or not working at '{args.ffmpeg}'. Please check your path.")
        sys.exit(1)
        
    print(f"Reading raw video snippet from {args.raw_video}...")
    # Skip potential junk at start of raw stream (e.g. 57 bytes or so)
    # 512KB is plenty to test the first few H.264 keyframes
    with open(args.raw_video, 'rb') as f:
        # Seek past initial bytes if needed
        f.seek(57)
        raw_video_data = f.read(512 * 1024)
        
    # Standard PPS byte sequence for screen recordings
    pps = b'\x00\x00\x00\x01\x28\xee\x3c\x80\x00'
    
    # Generate candidates (width and height must be multiples of 16 for H.264 macroblocks)
    candidates = []
    for w in range(args.min_w, args.max_w + 1, 16):
        for h in range(args.min_h, args.max_h + 1, 16):
            aspect = w / h
            # Restrict to standard screen aspect ratios (1.0 to 2.4)
            if 1.0 <= aspect <= 2.4:
                candidates.append((w, h))
                
    total = len(candidates)
    print(f"Testing {total} resolution candidates in range {args.min_w}x{args.min_h} to {args.max_w}x{args.max_h}...")
    
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(test_resolution, w, h, raw_video_data, args.ffmpeg, pps): (w, h) 
            for w, h in candidates
        }
        count = 0
        for future in concurrent.futures.as_completed(futures):
            count += 1
            w, h, err_len = future.result()
            results.append((w, h, err_len))
            if count % 100 == 0 or count == total:
                print(f"Progress: {count}/{total} tested...")
                
    # Sort candidates by amount of stderr decoding warnings (lowest first)
    results.sort(key=lambda x: x[2])
    
    print("\nTop 5 Candidate Resolutions:")
    for w, h, err_len in results[:5]:
        print(f" - {w}x{h}: {err_len} bytes of ffmpeg logs")
        
    best_w, best_h, best_err = results[0]
    print(f"\nBest Guess: {best_w}x{best_h} ({best_err} bytes of warnings/errors)")
    
    # Save a test frame using the best match SPS
    sps = make_sps(best_w // 16, best_h // 16)
    test_stream = b'\x00\x00\x00\x01' + sps + pps + raw_video_data
    temp_h264 = "temp_brute_force.h264"
    with open(temp_h264, 'wb') as f:
        f.write(test_stream)
        
    print(f"Extracting first decoded frame to {args.output_frame}...")
    subprocess.run([
        args.ffmpeg, '-y', '-i', temp_h264, 
        '-vframes', '1', 
        args.output_frame
    ], capture_output=True)
    
    if os.path.exists(temp_h264):
        os.remove(temp_h264)
        
    print("Done! Open the extracted frame to verify if the image is clear and undistorted.")

if __name__ == '__main__':
    main()
