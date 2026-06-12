#!/usr/bin/env python3
import struct
import os
import argparse
import sys

def find_boxes(data, offset=0, parent_path=""):
    boxes = []
    i = offset
    while i < len(data):
        if i + 8 > len(data):
            break
        size, = struct.unpack(">I", data[i:i+4])
        # Decode box type as ASCII/Latin1
        box_type = data[i+4:i+8].decode('latin1', errors='ignore')
        
        if size == 0:  # Extends to end of file
            size = len(data) - i
        elif size == 1:  # 64-bit size
            if i + 16 > len(data):
                break
            size, = struct.unpack(">Q", data[i+8:i+16])
            
        path = f"{parent_path}/{box_type}" if parent_path else box_type
        boxes.append((path, i, size))
        
        # Container boxes that we want to parse recursively
        if box_type in ['moov', 'trak', 'mdia', 'minf', 'stbl', 'stsd', 'avc1']:
            header_size = 16 if size == 1 else 8
            if box_type == 'stsd':
                header_size = 16  # stsd has version/flags (4 bytes) + entry count (4 bytes)
            elif box_type == 'avc1':
                header_size = 86  # avc1 has 78 bytes of fields before children
            boxes.extend(find_boxes(data, i + header_size, path))
            
        i += size
    return boxes

def main():
    parser = argparse.ArgumentParser(description="Locate H.264 metadata box offsets (moov, stsd, avcC) inside an MP4 file.")
    parser.add_argument("file", help="Path to the MP4 file")
    parser.add_argument("--scan-size", type=int, default=50, help="Amount of megabytes to scan from the file start (default: 50MB)")
    
    args = parser.parse_args()
    
    if not os.path.exists(args.file):
        print(f"Error: File not found at '{args.file}'")
        sys.exit(1)
        
    file_size = os.path.getsize(args.file)
    print(f"File: {args.file}")
    print(f"File size: {file_size / (1024*1024):.2f} MB")
    
    # Read the specified initial portion of the file (moov is typically at start or end)
    scan_bytes = min(args.scan_size * 1024 * 1024, file_size)
    print(f"Scanning the first {scan_bytes / (1024*1024):.2f} MB for atom metadata...")
    
    with open(args.file, 'rb') as f:
        data = f.read(scan_bytes)
        
    boxes = find_boxes(data)
    
    print("\nDetected atoms of interest:")
    found_any = False
    for path, offset, size in boxes:
        if any(x in path for x in ['tkhd', 'stsd', 'avc1', 'avcC']):
            print(f" - Box: {path} at file offset {offset} (size: {size} bytes)")
            found_any = True
            
    if not found_any:
        print("No metadata boxes (stsd, avcC, etc.) were found in the scanned segment.")
        print("Note: If the file was not finalized at all, the 'moov' box might be completely missing.")

if __name__ == '__main__':
    main()
